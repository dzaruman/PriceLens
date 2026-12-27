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


def test_write_version_preserves_build_label(tmp_path):
    path = tmp_path / "version.py"
    path.write_text(
        '__version__ = "0.1.2"\nBUILD_LABEL = "тест"\n\n\ndef display_version():\n    return __version__\n',
        encoding="utf-8",
    )
    build_release.write_version("0.1.3", path)
    text = path.read_text(encoding="utf-8")
    assert '__version__ = "0.1.3"' in text
    assert 'BUILD_LABEL = "тест"' in text
    assert "def display_version():" in text


def test_copy_runtime_data_makes_release_self_contained(tmp_path):
    src = tmp_path / "project"
    (src / "cache").mkdir(parents=True)
    (src / "assets").mkdir()
    (src / "config.json").write_text('{"league": "Test"}', encoding="utf-8")
    (src / "cache" / "ru_names.json").write_text('{"items": {}}', encoding="utf-8")
    (src / "cache" / "zh_names.json").write_text('{"items": {}}', encoding="utf-8")
    (src / "assets" / "app.png").write_bytes(b"png")

    release = tmp_path / "release"
    (release / "cache").mkdir(parents=True)
    (release / "cache" / "stale.json").write_text("{}", encoding="utf-8")

    copied = build_release.copy_runtime_data(src, release)

    assert copied == ["config.json", "cache", "assets"]
    assert (release / "config.json").read_text(encoding="utf-8") == '{"league": "Test"}'
    assert (release / "cache" / "ru_names.json").exists()
    assert not (release / "cache" / "zh_names.json").exists()
    assert not (release / "cache" / "stale.json").exists()
    assert (release / "assets" / "app.png").read_bytes() == b"png"


def test_create_release_zip_packs_app_and_skips_logs(tmp_path):
    release = tmp_path / "PriceLens-v0.2.0"
    (release / "_internal").mkdir(parents=True)
    (release / "assets").mkdir()
    (release / "cache" / "icons").mkdir(parents=True)
    (release / "PriceLens.exe").write_bytes(b"exe")
    (release / "_internal" / "data.bin").write_bytes(b"data")
    (release / "assets" / "app.png").write_bytes(b"png")
    (release / "cache" / "ru_names.json").write_text('{"items": {}}', encoding="utf-8")
    (release / "cache" / "zh_names.json").write_text('{"items": {}}', encoding="utf-8")
    (release / "cache" / "prices.json").write_text("{}", encoding="utf-8")
    (release / "cache" / "etags.json").write_text("{}", encoding="utf-8")
    (release / "cache" / "icons" / "alch.webp").write_bytes(b"icon")
    (release / "overlay.log").write_text("log", encoding="utf-8")
    (release / "update.log").write_text("log", encoding="utf-8")

    zip_path = build_release.create_release_zip(release, tmp_path / "PriceLens-v0.2.0.zip")
    import zipfile

    with zipfile.ZipFile(zip_path) as archive:
        names = set(archive.namelist())
    assert names == {
        "PriceLens.exe",
        "_internal/data.bin",
        "assets/app.png",
        "cache/ru_names.json",
        "cache/icons/alch.webp",
    }


def test_install_release_dir_replaces_existing_release(tmp_path):
    project = tmp_path / "project"
    (project / "assets").mkdir(parents=True)
    (project / "assets" / "app.png").write_bytes(b"png")
    built = tmp_path / "dist"
    (built / "_internal").mkdir(parents=True)
    (built / "PriceLens.exe").write_bytes(b"new exe")
    (built / "_internal" / "data.bin").write_bytes(b"new data")
    release = tmp_path / "releases" / "PriceLens-v0.3.0"
    release.mkdir(parents=True)
    (release / "old.txt").write_text("old", encoding="utf-8")

    copied = build_release.install_release_dir(built, release, project)

    assert copied == ["assets"]
    assert (release / "PriceLens.exe").read_bytes() == b"new exe"
    assert (release / "assets" / "app.png").read_bytes() == b"png"
    assert not (release / "old.txt").exists()


def test_install_release_dir_keeps_old_release_when_target_is_locked(tmp_path, monkeypatch):
    built = tmp_path / "dist"
    built.mkdir()
    (built / "PriceLens.exe").write_bytes(b"new")
    release = tmp_path / "releases" / "PriceLens-v0.3.0"
    release.mkdir(parents=True)
    (release / "PriceLens.exe").write_bytes(b"old")
    (release / "keep.txt").write_text("old", encoding="utf-8")

    original_rename = Path.rename

    def fake_rename(self, target):
        if self == release:
            raise PermissionError("locked")
        return original_rename(self, target)

    monkeypatch.setattr(Path, "rename", fake_rename)

    import pytest

    with pytest.raises(PermissionError):
        build_release.install_release_dir(built, release, tmp_path / "project")
    assert (release / "PriceLens.exe").read_bytes() == b"old"
    assert (release / "keep.txt").read_text(encoding="utf-8") == "old"
    assert not list((tmp_path / "releases").glob(".*.new-*"))


SAMPLE_CHANGELOG = """# История изменений

## [Unreleased]

### Добавлено
- Новая кнопка.

## [0.1.0] - 2026-01-01

### Добавлено
- Первый выпуск.
"""


def test_move_unreleased_to_version_creates_release_section(tmp_path):
    path = tmp_path / "CHANGELOG.md"
    path.write_text(SAMPLE_CHANGELOG, encoding="utf-8")

    assert build_release.move_unreleased_to_version("0.1.1", "2026-12-22", path) is True

    text = path.read_text(encoding="utf-8")
    assert "## [Unreleased]\n\n## [0.1.1] - 2026-12-22\n\n### Добавлено\n- Новая кнопка." in text
    assert text.index("## [0.1.1] - 2026-12-22") < text.index("## [0.1.0] - 2026-01-01")
    assert build_release.changelog_notes("0.1.1", path) == "### Добавлено\n- Новая кнопка."
    assert build_release.changelog_notes("0.1.0", path) == "### Добавлено\n- Первый выпуск."
    assert build_release.move_unreleased_to_version("0.1.2", "2026-12-23", path) is False


def test_move_unreleased_returns_false_when_empty_or_missing(tmp_path):
    path = tmp_path / "CHANGELOG.md"
    assert build_release.move_unreleased_to_version("0.1.1", "2026-12-22", path) is False
    path.write_text("# Changelog\n\n## [Unreleased]\n\n## [0.1.0] - 2026-01-01\n\n- old\n", encoding="utf-8")
    assert build_release.move_unreleased_to_version("0.1.1", "2026-12-22", path) is False
    assert build_release.changelog_notes("9.9.9", path) == ""


def test_project_changelog_has_versions_and_release_notes():
    changelog = Path(__file__).resolve().parent.parent / "CHANGELOG.md"
    assert changelog.exists()
    text = changelog.read_text(encoding="utf-8")
    assert "## [Unreleased]" in text
    assert "## [0.1." in text
    notes = build_release.changelog_notes("0.1.124", changelog)
    assert notes.startswith("### ")


def test_publish_github_release_creates_or_uploads(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(build_release, "_run", lambda cmd: calls.append(cmd) or 0)

    class Result:
        def __init__(self, rc):
            self.returncode = rc

    monkeypatch.setattr(build_release.subprocess, "run", lambda *a, **k: Result(1))
    zip_path = tmp_path / "PriceLens-v0.2.0.zip"
    assert build_release.publish_github_release("0.2.0", zip_path, notes="### Добавлено\n- Кнопка.") == 0
    assert calls[-1][:4] == ["gh", "release", "create", "v0.2.0"]
    assert "--latest" in calls[-1]
    assert calls[-1][calls[-1].index("--notes") + 1] == "### Добавлено\n- Кнопка."

    calls.clear()
    monkeypatch.setattr(build_release.subprocess, "run", lambda *a, **k: Result(0))
    assert build_release.publish_github_release("0.2.0", zip_path, notes="### Исправлено\n- Баг.") == 0
    assert calls[0][:4] == ["gh", "release", "upload", "v0.2.0"]
    assert "--clobber" in calls[0]
    assert calls[-1][:4] == ["gh", "release", "edit", "v0.2.0"]
    assert calls[-1][calls[-1].index("--notes") + 1] == "### Исправлено\n- Баг."

    calls.clear()
    assert build_release.publish_github_release("0.2.0", zip_path) == 0
    assert calls[-1][calls[-1].index("--notes") + 1] == "PriceLens v0.2.0"
