"""Сборка словаря русских названий баз предметов из trade2 API.

Запросы:
    GET https://www.pathofexile.com/api/trade2/data/items  (английские названия)
    GET https://ru.pathofexile.com/api/trade2/data/items   (русские названия)

Списки выровнены по категориям и позициям; результат сохраняется в
cache/trade2_bases.json в виде {"ru": {"<ru>": "<en>"}} и используется
как запасной резолвер, если названия базы нет в base_types.json.
"""

import argparse
import json
import re
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

USER_AGENT = "PriceLens/1.0 (Windows; mod price checker)"
TIMEOUT = 40
URLS = {
    "en": "https://www.pathofexile.com/api/trade2/data/items",
    "ru": "https://ru.pathofexile.com/api/trade2/data/items",
}

_NON_WORD_RE = re.compile(r"[^0-9a-zа-яё]+", re.IGNORECASE)


def _norm(text: str) -> str:
    value = str(text or "").lower().replace("ё", "е")
    return _NON_WORD_RE.sub(" ", value).strip()


def _entry_text(entry: dict) -> str:
    if not isinstance(entry, dict):
        return ""
    for key in ("type", "name", "text"):
        value = entry.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _is_unique(entry: dict) -> bool:
    flags = entry.get("flags") if isinstance(entry, dict) else None
    return bool(isinstance(flags, dict) and flags.get("unique"))


def _split_unique(entries: list) -> tuple[list, list]:
    base = [entry for entry in entries if not _is_unique(entry)]
    unique = [entry for entry in entries if _is_unique(entry)]
    return base, unique


def _align_by_anchor(ru_entries: list, en_entries: list, ru_to_en: dict[str, str]) -> list[tuple]:
    """Выравнивает списки с лишними/недостающими записями по известным переводам."""
    pairs: list[tuple] = []
    ru_index = 0
    en_index = 0
    while ru_index < len(ru_entries) and en_index < len(en_entries):
        ru_text = _entry_text(ru_entries[ru_index])
        en_text = _entry_text(en_entries[en_index])
        translated = ru_to_en.get(_norm(ru_text))
        if translated is None or translated == en_text:
            pairs.append((ru_entries[ru_index], en_entries[en_index]))
            ru_index += 1
            en_index += 1
            continue
        next_ru = (
            ru_to_en.get(_norm(_entry_text(ru_entries[ru_index + 1])))
            if ru_index + 1 < len(ru_entries)
            else None
        )
        next_en = _entry_text(en_entries[en_index + 1]) if en_index + 1 < len(en_entries) else None
        if next_ru == en_text:
            ru_index += 1
        elif translated == next_en:
            en_index += 1
        else:
            pairs.append((ru_entries[ru_index], en_entries[en_index]))
            ru_index += 1
            en_index += 1
    return pairs


def _load_existing_bases() -> dict[str, str]:
    path = Path(__file__).resolve().parent.parent / "cache" / "base_types.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return {}
    ru_map = (data.get("bases") or {}).get("ru") if isinstance(data, dict) else None
    if not isinstance(ru_map, dict):
        return {}
    return {_norm(key): str(value) for key, value in ru_map.items() if isinstance(value, str)}


def build_trade2_bases(session: requests.Session | None = None, timeout: int = TIMEOUT) -> dict:
    session = session or requests.Session()
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}

    def load(lang: str):
        response = session.get(URLS[lang], headers=headers, timeout=timeout)
        if response.status_code != 200:
            return None
        data = response.json()
        return data.get("result") if isinstance(data, dict) else None

    with ThreadPoolExecutor(max_workers=2) as pool:
        en_data, ru_data = pool.map(lambda lang: load(lang), ("en", "ru"))
    if not isinstance(en_data, list) or not isinstance(ru_data, list):
        raise RuntimeError("trade2 data/items недоступен")

    en_cats = {str(cat.get("id")): cat for cat in en_data if isinstance(cat, dict)}
    ru_cats = {str(cat.get("id")): cat for cat in ru_data if isinstance(cat, dict)}
    existing = _load_existing_bases()
    mapping_ru: dict[str, str] = {}
    mapping_en: dict[str, str] = {}
    uniques_ru: dict[str, str] = {}
    uniques_en: dict[str, str] = {}
    unique_bases: dict[str, str] = {}
    display_ru: dict[str, str] = {}
    display_en: dict[str, str] = {}
    mismatched = 0

    def add(ru_text: str, en_text: str) -> None:
        ru_text = str(ru_text or "").strip()
        en_text = str(en_text or "").strip()
        if not ru_text or not en_text:
            return
        mapping_ru.setdefault(_norm(ru_text), en_text)
        mapping_en.setdefault(_norm(en_text), ru_text)
        display_ru.setdefault(_norm(ru_text), ru_text)
        display_en.setdefault(_norm(en_text), en_text)

    def add_unique(ru_entry: dict, en_entry: dict) -> None:
        ru_name = str(ru_entry.get("name") or "").strip()
        en_name = str(en_entry.get("name") or "").strip()
        if not ru_name or not en_name:
            return
        key_ru = _norm(ru_name)
        if key_ru:
            uniques_ru.setdefault(key_ru, en_name)
        key_en = _norm(en_name)
        if key_en:
            uniques_en.setdefault(key_en, ru_name)
        en_base = str(en_entry.get("type") or "").strip()
        if en_name and en_base:
            unique_bases.setdefault(en_name, en_base)

    for cat_id, ru_cat in ru_cats.items():
        en_cat = en_cats.get(cat_id)
        if not isinstance(en_cat, dict):
            mismatched += 1
            continue
        ru_entries = ru_cat.get("entries") if isinstance(ru_cat.get("entries"), list) else []
        en_entries = en_cat.get("entries") if isinstance(en_cat.get("entries"), list) else []
        if len(ru_entries) == len(en_entries):
            for ru_entry, en_entry in zip(ru_entries, en_entries):
                if _is_unique(ru_entry) and isinstance(ru_entry, dict) and isinstance(en_entry, dict):
                    if ru_entry.get("type") and en_entry.get("type"):
                        add(ru_entry.get("type"), en_entry.get("type"))
                    add_unique(ru_entry, en_entry)
                add(_entry_text(ru_entry), _entry_text(en_entry))
            continue
        mismatched += 1
        ru_base, ru_unique = _split_unique(ru_entries)
        en_base, en_unique = _split_unique(en_entries)
        if len(ru_unique) == len(en_unique):
            for ru_entry, en_entry in zip(ru_unique, en_unique):
                if isinstance(ru_entry, dict) and isinstance(en_entry, dict):
                    add(ru_entry.get("type"), en_entry.get("type"))
                    add_unique(ru_entry, en_entry)
        for ru_entry, en_entry in _align_by_anchor(ru_base, en_base, existing):
            add(_entry_text(ru_entry), _entry_text(en_entry))
    return {
        "source": "pathofexile.com/api/trade2/data/items (en + ru)",
        "mismatched_categories": mismatched,
        "ru": mapping_ru,
        "en": mapping_en,
        "uniques_ru": uniques_ru,
        "uniques_en": uniques_en,
        "unique_bases": unique_bases,
        "display_ru": display_ru,
        "display_en": display_en,
    }


def _write_json_atomic(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with open(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, separators=(",", ":"))
        Path(tmp_name).replace(path)
    except Exception:
        try:
            Path(tmp_name).unlink()
        except OSError:
            pass
        raise


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Сборка русских названий баз из trade2")
    parser.add_argument("--output", default="", help="путь к итоговому JSON")
    args = parser.parse_args(argv)
    result = build_trade2_bases()
    root = Path(__file__).resolve().parent.parent
    output = Path(args.output) if args.output else root / "cache" / "trade2_bases.json"
    _write_json_atomic(output, result)
    print(
        f"Баз из trade2: {len(result['ru'])} ru, {len(result['en'])} en "
        f"(несовпавших категорий: {result['mismatched_categories']})"
    )
    print(f"Сохранено: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
