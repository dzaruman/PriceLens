import threading
import zipfile
from pathlib import Path

import pytest

from pricelens import updater as up


def _release(tag="v0.2.0", assets=None):
    return {
        "tag_name": tag,
        "name": f"PriceLens {tag}",
        "body": "release notes",
        "assets": assets
        if assets is not None
        else [
            {"name": "PriceLens-v0.2.0.zip", "browser_download_url": "https://github.com/dzaruman/PriceLens/releases/download/v0.2.0/PriceLens-v0.2.0.zip", "size": 123},
            {"name": "notes.txt", "browser_download_url": "https://example.com/notes.txt", "size": 10},
        ],
    }


class FakeResponse:
    def __init__(self, status_code=200, data=None, chunks=None):
        self.status_code = status_code
        self.data = data
        self.chunks = chunks or []
        self.headers = {}

    def json(self):
        if isinstance(self.data, Exception):
            raise self.data
        return self.data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError("http error")

    def iter_content(self, chunk_size=1):
        yield from self.chunks

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class FakeSession:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        if self.error is not None:
            raise self.error
        return self.response


def test_is_newer_compares_numeric_versions():
    assert up.is_newer("0.1.21", "0.1.20")
    assert up.is_newer("0.2.0", "0.1.99")
    assert up.is_newer("1.0.0", "0.9.9")
    assert up.is_newer("v0.2.0", "0.1.20")
    assert not up.is_newer("0.1.20", "0.1.20")
    assert not up.is_newer("0.2", "0.2.0")
    assert not up.is_newer("0.1.19", "0.1.20")


def test_parse_release_returns_update_with_preferred_zip_asset():
    info = up.parse_release(_release(), "0.1.20")
    assert info is not None
    assert info.version == "0.2.0"
    assert info.tag == "v0.2.0"
    assert info.asset_name == "PriceLens-v0.2.0.zip"
    assert info.size == 123
    assert info.notes == "release notes"


def test_parse_release_ignores_same_or_older_and_missing_zip():
    assert up.parse_release(_release("v0.1.20"), "0.1.20") is None
    assert up.parse_release(_release("v0.1.19"), "0.1.20") is None
    no_zip = _release(assets=[{"name": "readme.txt", "browser_download_url": "https://example.com/readme.txt"}])
    assert up.parse_release(no_zip, "0.1.20") is None
    assert up.parse_release(None, "0.1.20") is None


def test_check_for_update_uses_api_and_handles_errors():
    session = FakeSession(FakeResponse(200, _release()))
    info = up.check_for_update("0.1.20", "dzaruman/PriceLens", session=session, token="secret")
    assert info is not None and info.version == "0.2.0"
    url, kwargs = session.calls[0]
    assert url == "https://api.github.com/repos/dzaruman/PriceLens/releases/latest"
    assert kwargs["headers"]["Authorization"] == "Bearer secret"
    assert kwargs["headers"]["User-Agent"] == up.USER_AGENT

    assert up.check_for_update("0.1.20", session=FakeSession(FakeResponse(404))) is None
    assert up.check_for_update("0.1.20", session=FakeSession(FakeResponse(200, ValueError("bad json")))) is None
    assert up.check_for_update("0.1.20", session=FakeSession(error=RuntimeError("offline"))) is None


def test_download_asset_writes_file_and_uses_token_only_for_github(tmp_path):
    response = FakeResponse(200, chunks=[b"abc", b"def"])
    session = FakeSession(response)
    dest = tmp_path / "update.zip"
    up.download_asset(
        "https://github.com/dzaruman/PriceLens/releases/download/v0.2.0/PriceLens-v0.2.0.zip",
        dest,
        token="secret",
        session=session,
    )
    assert dest.read_bytes() == b"abcdef"
    _, kwargs = session.calls[0]
    assert kwargs["headers"]["Authorization"] == "Bearer secret"
    assert kwargs["stream"] is True

    other = FakeSession(FakeResponse(200, chunks=[b"x"]))
    up.download_asset("https://example.com/file.zip", tmp_path / "other.zip", token="secret", session=other)
    assert "Authorization" not in other.calls[0][1]["headers"]


def test_download_asset_removes_partial_file_on_error(tmp_path):
    session = FakeSession(FakeResponse(500))
    dest = tmp_path / "update.zip"
    with pytest.raises(RuntimeError):
        up.download_asset("https://example.com/file.zip", dest, session=session)
    assert not dest.exists()
    assert not (tmp_path / "update.zip.part").exists()


def _make_zip(path, files):
    with zipfile.ZipFile(path, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)


def test_extract_update_accepts_nested_folder_and_flattens_payload(tmp_path):
    archive = tmp_path / "update.zip"
    _make_zip(
        archive,
        {
            "PriceLens-v0.2.0/PriceLens.exe": b"exe",
            "PriceLens-v0.2.0/_internal/data.bin": b"data",
            "PriceLens-v0.2.0/assets/app.png": b"png",
        },
    )
    payload = up.extract_update(archive, tmp_path / "staging")
    assert payload.name == "PriceLens-v0.2.0"
    assert (payload / "PriceLens.exe").read_bytes() == b"exe"
    assert (payload / "_internal" / "data.bin").read_bytes() == b"data"


def test_extract_update_rejects_zip_slip(tmp_path):
    archive = tmp_path / "evil.zip"
    _make_zip(archive, {"../evil.txt": b"x"})
    with pytest.raises(ValueError):
        up.extract_update(archive, tmp_path / "staging")
    assert not (tmp_path / "evil.txt").exists()


def test_extract_update_requires_exe_and_internal(tmp_path):
    bad = tmp_path / "bad.zip"
    _make_zip(bad, {"_internal/a.txt": b"x"})
    with pytest.raises(ValueError):
        up.extract_update(bad, tmp_path / "staging1")

    bad2 = tmp_path / "bad2.zip"
    _make_zip(bad2, {"PriceLens.exe": b"exe"})
    with pytest.raises(ValueError):
        up.extract_update(bad2, tmp_path / "staging2")


def test_build_apply_script_quotes_paths_and_preserves_user_data(tmp_path):
    install = tmp_path / "O'Neil app"
    staging = install / ".update"
    script = up.build_apply_script(staging, install, "PriceLens.exe", 1234, "0.2.0")
    assert "$parentPid = 1234" in script
    assert str(install).replace("'", "''") in script
    assert "config.json" in script and "cache" in script and "overlay.log" in script
    assert "Get-Process -Id $parentPid" in script
    assert "Start-Process -FilePath (Join-Path $installDir $exeName)" in script
    assert "$version = '0.2.0'" in script
    assert "$restart = $true" in script


def test_build_apply_script_can_skip_restart(tmp_path):
    script = up.build_apply_script(tmp_path / "staging", tmp_path / "install", restart=False)
    assert "$restart = $false" in script


def test_apply_script_replaces_app_files_and_preserves_user_data(tmp_path):
    import subprocess

    install = tmp_path / "install"
    install.mkdir()
    (install / "config.json").write_text('{"league": "Mine"}', encoding="utf-8")
    (install / "cache").mkdir()
    (install / "cache" / "prices.json").write_text("{}", encoding="utf-8")
    (install / "overlay.log").write_text("log", encoding="utf-8")
    (install / "PriceLens.exe").write_bytes(b"old")
    (install / "_internal").mkdir()
    (install / "_internal" / "old.bin").write_bytes(b"old")

    staging = install / ".update"
    staging.mkdir()
    (staging / "PriceLens.exe").write_bytes(b"new")
    (staging / "_internal").mkdir()
    (staging / "_internal" / "new.bin").write_bytes(b"new")
    (staging / "assets").mkdir()
    (staging / "assets" / "app.png").write_bytes(b"png")
    (staging / "config.json").write_text('{"league": "Wrong"}', encoding="utf-8")
    (staging / "cache").mkdir()
    (staging / "cache" / "prices.json").write_text('{"bad": true}', encoding="utf-8")
    (staging / "cache" / "trade2_bases.json").write_text('{"ru": {}}', encoding="utf-8")

    script_path = up.apply_update(
        staging,
        install,
        version="0.1.22",
        spawn=False,
        temp_root=tmp_path,
        restart=False,
    )
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script_path)],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert (install / "PriceLens.exe").read_bytes() == b"new"
    assert (install / "_internal" / "new.bin").exists()
    assert not (install / "_internal" / "old.bin").exists()
    assert (install / "assets" / "app.png").exists()
    assert (install / "config.json").read_text(encoding="utf-8") == '{"league": "Mine"}'
    assert (install / "cache" / "prices.json").read_text(encoding="utf-8") == "{}"
    assert (install / "cache" / "trade2_bases.json").read_text(encoding="utf-8") == '{"ru": {}}'
    assert (install / "overlay.log").exists()
    assert not staging.exists()
    assert "установлено" in (install / "update.log").read_text(encoding="utf-8-sig")


def test_apply_update_writes_utf8_bom_script_without_spawning(tmp_path):
    script_path = up.apply_update(
        tmp_path / "staging",
        tmp_path / "install",
        version="0.2.0",
        spawn=False,
        temp_root=tmp_path,
    )
    raw = script_path.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")
    assert "PriceLens.exe" in raw.decode("utf-8-sig")


def test_apply_update_spawned_helper_actually_applies_update(tmp_path):
    import time

    install = tmp_path / "install"
    install.mkdir()
    (install / "PriceLens.exe").write_bytes(b"old")
    (install / "_internal").mkdir()
    (install / "_internal" / "old.bin").write_bytes(b"old")
    (install / "config.json").write_text('{"league": "Mine"}', encoding="utf-8")
    staging = install / ".update"
    staging.mkdir()
    (staging / "PriceLens.exe").write_bytes(b"new")
    (staging / "_internal").mkdir()
    (staging / "_internal" / "new.bin").write_bytes(b"new")
    (staging / "config.json").write_text('{"league": "Wrong"}', encoding="utf-8")

    up.apply_update(
        staging,
        install,
        version="0.2.0",
        parent_pid=0,
        temp_root=tmp_path,
        restart=False,
    )
    deadline = time.time() + 20
    while time.time() < deadline:
        log_path = install / "update.log"
        if log_path.exists():
            try:
                log_text = log_path.read_text(encoding="utf-8-sig")
            except OSError:
                log_text = ""
            if "установлено" in log_text and not (install / "_internal" / "old.bin").exists():
                break
        time.sleep(0.2)
    assert (install / "PriceLens.exe").read_bytes() == b"new"
    assert (install / "_internal" / "new.bin").exists()
    assert not (install / "_internal" / "old.bin").exists()
    assert (install / "config.json").read_text(encoding="utf-8") == '{"league": "Mine"}'
    assert "установлено" in (install / "update.log").read_text(encoding="utf-8-sig")


def _info():
    return up.UpdateInfo(
        version="0.2.0",
        tag="v0.2.0",
        asset_url="https://github.com/dzaruman/PriceLens/releases/download/v0.2.0/PriceLens-v0.2.0.zip",
        asset_name="PriceLens-v0.2.0.zip",
    )


def test_update_manager_check_and_apply_flow(tmp_path):
    states = []
    applied = {}
    quit_event = threading.Event()

    def fake_check(version, repo, session=None, token=""):
        assert version == "0.1.20"
        assert repo == "dzaruman/PriceLens"
        assert token == "tok"
        return _info()

    def fake_download(url, dest, token="", session=None):
        Path(dest).write_bytes(b"zip")

    def fake_extract(zip_path, dest):
        dest = Path(dest)
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "PriceLens.exe").write_bytes(b"exe")
        (dest / "_internal").mkdir()
        return dest

    def fake_apply(payload, app_dir, exe_name="", parent_pid=None, version=""):
        applied.update(
            payload=payload,
            app_dir=app_dir,
            exe_name=exe_name,
            parent_pid=parent_pid,
            version=version,
        )
        return Path("apply.ps1")

    manager = up.UpdateManager(
        current_version="0.1.20",
        repo="dzaruman/PriceLens",
        app_dir=tmp_path,
        token="tok",
        on_state=states.append,
        check_fn=fake_check,
        download_fn=fake_download,
        extract_fn=fake_extract,
        apply_fn=fake_apply,
    )
    info = manager.check()
    assert info is not None and info.version == "0.2.0"
    assert manager.snapshot()["status"] == "available"
    assert states[-1]["status"] == "available"

    assert manager.apply_async(quit_event.set) is True
    assert quit_event.wait(3)
    manager._apply_thread.join(3)
    assert manager.snapshot()["status"] == "applying"
    assert applied["version"] == "0.2.0"
    assert applied["app_dir"] == tmp_path
    assert (tmp_path / ".update" / "PriceLens.exe").exists()


def test_update_manager_reports_download_error_without_quitting(tmp_path):
    states = []
    quit_called = []

    manager = up.UpdateManager(
        current_version="0.1.20",
        app_dir=tmp_path,
        on_state=states.append,
        check_fn=lambda *a, **k: _info(),
        download_fn=lambda *a, **k: (_ for _ in ()).throw(OSError("disk full")),
        extract_fn=lambda *a, **k: tmp_path,
        apply_fn=lambda *a, **k: Path("x.ps1"),
    )
    manager.check()
    assert manager.apply_async(lambda: quit_called.append(1)) is True
    manager._apply_thread.join(3)
    snapshot = manager.snapshot()
    assert snapshot["status"] == "error"
    assert "disk full" in snapshot["error"]
    assert quit_called == []
    assert states[-1]["status"] == "error"


def test_resolve_update_token_prefers_environment(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "env-token")
    assert up.resolve_update_token({"update_token": "config-token"}) == "env-token"
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("GH_TOKEN", raising=False)
    assert up.resolve_update_token({"update_token": "config-token"}) == "config-token"
    assert up.resolve_update_token({}) == ""
