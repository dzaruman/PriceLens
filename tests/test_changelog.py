import sys
from pathlib import Path

from pricelens.changelog import format_version_heading, load_changelog, parse_changelog

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build_release  # noqa: E402

SAMPLE = """# История изменений

Формат основан на Keep a Changelog.

## [Unreleased]

## [0.1.35] - 2026-12-22

### Добавлено
- Окно настроек.
- Раздел «История изменений»
  с продолжением на следующей строке.

### Исправлено
- Мелкие ошибки.

## [0.1.0] - 2026-01-01

### Добавлено
- Первый выпуск.

[0.1.35]: https://example.com/v0.1.35
"""


def test_parse_changelog_extracts_versions_groups_and_items():
    entries = parse_changelog(SAMPLE)
    assert [entry["version"] for entry in entries] == ["0.1.35", "0.1.0"]
    first = entries[0]
    assert first["date"] == "2026-12-22"
    assert [group["title"] for group in first["groups"]] == ["Добавлено", "Исправлено"]
    assert first["groups"][0]["items"] == [
        "Окно настроек.",
        "Раздел «История изменений» с продолжением на следующей строке.",
    ]
    assert first["groups"][1]["items"] == ["Мелкие ошибки."]


def test_parse_changelog_skips_empty_versions_and_reference_links():
    entries = parse_changelog(SAMPLE)
    assert all(entry["version"] != "Unreleased" for entry in entries)
    assert all(item != "https://example.com/v0.1.35" for entry in entries for group in entry["groups"] for item in group["items"])


def test_parse_changelog_handles_empty_text():
    assert parse_changelog("") == []
    assert parse_changelog(None) == []


def test_parse_flat_changelog_without_versions():
    flat = """# История изменений PriceLens

## Все изменения

- Окно настроек.
- Раздел «История изменений»
  с продолжением.
"""
    entries = parse_changelog(flat)
    assert len(entries) == 1
    entry = entries[0]
    assert entry["version"] == "Все изменения"
    assert entry["date"] == ""
    assert entry["groups"] == [
        {"title": "", "items": ["Окно настроек.", "Раздел «История изменений» с продолжением."]}
    ]
    assert format_version_heading(entry) == "Все изменения"


def test_format_version_heading():
    assert format_version_heading({"version": "0.1.35", "date": "2026-12-22"}) == "v0.1.35 · 22.12.2026"
    assert format_version_heading({"version": "Unreleased", "date": ""}) == "В разработке"
    assert format_version_heading({"version": "0.2.0", "date": ""}) == "v0.2.0"


def test_load_changelog_reads_file_and_tolerates_missing(tmp_path):
    path = tmp_path / "CHANGELOG.md"
    path.write_text(SAMPLE, encoding="utf-8")
    assert [entry["version"] for entry in load_changelog(path)] == ["0.1.35", "0.1.0"]
    assert load_changelog(tmp_path / "missing.md") == []
    assert load_changelog(None) == []


def test_project_changelog_is_parseable_and_release_ships_it():
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    entries = load_changelog(ROOT / "CHANGELOG.md")
    assert entries
    # Раздел Unreleased может быть заполнен до сборки релиза — проверяем последнюю выпущенную версию.
    latest = next((entry for entry in entries if entry["version"][:1].isdigit()), None)
    assert latest is not None
    assert latest["date"]
    assert latest["groups"]
    items = [item for group in latest["groups"] for item in group["items"]]
    assert items
    assert all(item.strip() for item in items)
    assert any("## [" in line for line in text.splitlines())
    assert "CHANGELOG.md" in build_release.RUNTIME_DATA
