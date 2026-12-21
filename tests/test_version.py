import re
import sys
from pathlib import Path

from pricelens.version import __version__

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import build_release  # noqa: E402


def test_version_has_semver_format():
    assert re.fullmatch(r"\d+\.\d+\.\d+", __version__)


def test_bump_patch_increments_last_number():
    assert build_release.bump_patch("1.0.0") == "1.0.1"
    assert build_release.bump_patch("2.9.9") == "2.9.10"


def test_read_and_write_version_roundtrip(tmp_path):
    path = tmp_path / "version.py"
    build_release.write_version("0.1.2", path)
    assert build_release.read_version(path) == "0.1.2"


def test_copy_runtime_data_makes_release_self_contained(tmp_path):
    src = tmp_path / "project"
    (src / "cache").mkdir(parents=True)
    (src / "assets").mkdir()
    (src / "config.json").write_text('{"league": "Test"}', encoding="utf-8")
    (src / "cache" / "ru_names.json").write_text('{"items": {}}', encoding="utf-8")
    (src / "assets" / "app.png").write_bytes(b"png")

    release = tmp_path / "release"
    (release / "cache").mkdir(parents=True)
    (release / "cache" / "stale.json").write_text("{}", encoding="utf-8")

    copied = build_release.copy_runtime_data(src, release)

    assert copied == ["config.json", "cache", "assets"]
    assert (release / "config.json").read_text(encoding="utf-8") == '{"league": "Test"}'
    assert (release / "cache" / "ru_names.json").exists()
    assert not (release / "cache" / "stale.json").exists()
    assert (release / "assets" / "app.png").read_bytes() == b"png"


def test_create_release_zip_packs_app_and_skips_logs(tmp_path):
    release = tmp_path / "PriceLens-v0.2.0"
    (release / "_internal").mkdir(parents=True)
    (release / "assets").mkdir()
    (release / "PriceLens.exe").write_bytes(b"exe")
    (release / "_internal" / "data.bin").write_bytes(b"data")
    (release / "assets" / "app.png").write_bytes(b"png")
    (release / "overlay.log").write_text("log", encoding="utf-8")
    (release / "update.log").write_text("log", encoding="utf-8")

    zip_path = build_release.create_release_zip(release, tmp_path / "PriceLens-v0.2.0.zip")
    import zipfile

    with zipfile.ZipFile(zip_path) as archive:
        names = set(archive.namelist())
    assert names == {"PriceLens.exe", "_internal/data.bin", "assets/app.png"}


def test_publish_github_release_creates_or_uploads(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(build_release, "_run", lambda cmd: calls.append(cmd) or 0)

    class Result:
        def __init__(self, rc):
            self.returncode = rc

    monkeypatch.setattr(build_release.subprocess, "run", lambda *a, **k: Result(1))
    zip_path = tmp_path / "PriceLens-v0.2.0.zip"
    assert build_release.publish_github_release("0.2.0", zip_path) == 0
    assert calls[-1][:4] == ["gh", "release", "create", "v0.2.0"]
    assert "--latest" in calls[-1]

    calls.clear()
    monkeypatch.setattr(build_release.subprocess, "run", lambda *a, **k: Result(0))
    assert build_release.publish_github_release("0.2.0", zip_path) == 0
    assert calls[-1][:4] == ["gh", "release", "upload", "v0.2.0"]
    assert "--clobber" in calls[-1]
