from __future__ import annotations

import re
from pathlib import Path

CHANGELOG_NAME = "CHANGELOG.md"

_VERSION_RE = re.compile(r"^## \[(?P<version>[^\]]+)\](?:\s*-\s*(?P<date>\d{4}-\d{2}-\d{2}))?\s*$")
_SECTION_RE = re.compile(r"^##\s+(?P<title>(?!\[).+?)\s*$")
_GROUP_RE = re.compile(r"^###\s+(?P<title>.+?)\s*$")
_ITEM_RE = re.compile(r"^[-*]\s+(?P<text>.+?)\s*$")


def read_changelog_text(path) -> str:
    try:
        return Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


def parse_changelog(text: str) -> list[dict]:
    """Разобрать CHANGELOG.md в список разделов с группами изменений.

    Поддерживаются оба формата: по версиям ({"version": "0.1.35", "date": "2026-12-22",
    "groups": [{"title": "Добавлено", "items": ["..."]}]}) и плоский список изменений
    под обычным заголовком «## Все изменения» (version — текст заголовка, date пустая).
    Пустые разделы и версии без пунктов пропускаются.
    """
    entries: list[dict] = []
    current = None
    group = None
    for raw_line in (text or "").splitlines():
        line = raw_line.rstrip()
        version_match = _VERSION_RE.match(line)
        if version_match:
            current = {
                "version": version_match.group("version"),
                "date": version_match.group("date") or "",
                "groups": [],
            }
            entries.append(current)
            group = None
            continue
        section_match = _SECTION_RE.match(line)
        if section_match:
            current = {
                "version": section_match.group("title"),
                "date": "",
                "groups": [{"title": "", "items": []}],
            }
            entries.append(current)
            group = current["groups"][0]
            continue
        if current is None:
            continue
        group_match = _GROUP_RE.match(line)
        if group_match:
            group = {"title": group_match.group("title"), "items": []}
            current["groups"].append(group)
            continue
        if group is None:
            continue
        item_match = _ITEM_RE.match(line)
        if item_match:
            group["items"].append(item_match.group("text"))
        elif line.startswith((" ", "\t")) and group["items"] and line.strip():
            group["items"][-1] += " " + line.strip()
    return [
        {**entry, "groups": [group for group in entry["groups"] if group["items"]]}
        for entry in entries
        if any(group["items"] for group in entry["groups"])
    ]


def load_changelog(path) -> list[dict]:
    if path is None:
        return []
    return parse_changelog(read_changelog_text(path))


def format_version_heading(entry: dict) -> str:
    version = str(entry.get("version") or "")
    label = f"v{version}" if version[:1].isdigit() else ("В разработке" if version == "Unreleased" else version)
    date_str = str(entry.get("date") or "")
    if len(date_str) == 10 and date_str[4] == "-" and date_str[7] == "-":
        date_str = f"{date_str[8:10]}.{date_str[5:7]}.{date_str[:4]}"
    return f"{label} · {date_str}" if date_str else label
