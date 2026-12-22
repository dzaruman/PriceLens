import argparse
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import quote

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pricelens.dictionary import extract_title, extract_title_zh
from pricelens.ninja_client import USER_AGENT

POE2DB_URL = "https://poe2db.tw/ru/{slug}"
POE2DB_LANGUAGES = {
    "ru": {
        "url": POE2DB_URL,
        "file": "ru_names.json",
        "field": "name_ru",
        "extract": extract_title,
    },
    "zh": {
        "url": "https://poe2db.tw/tw/{slug}",
        "file": "zh_names.json",
        "field": "name_zh",
        "extract": extract_title_zh,
    },
}
POE2DB_CDN_ICON = "https://cdn.poe2db.tw/image/Art/2DItems/Currency/CurrencyModValues.webp"
PAUSE_SECONDS = 0.2
ICON_PAUSE_SECONDS = 0.05
TIMEOUT_SECONDS = 20
_PRICES_FILE = "prices.json"
_ICONS_DIR = "icons"
_OG_IMAGE_RE = re.compile(
    r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']'
    r'|<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']',
    re.IGNORECASE,
)


def extract_icon_url(html: str) -> str | None:
    match = _OG_IMAGE_RE.search(html or "")
    if not match:
        return None
    url = (match.group(1) or match.group(2) or "").strip()
    if not url.startswith("https://cdn.poe2db.tw/"):
        return None
    return url


def _response_text(response) -> str:
    content = getattr(response, "content", None)
    if isinstance(content, (bytes, bytearray)) and content:
        return content.decode("utf-8", errors="replace")
    return getattr(response, "text", "") or ""


def _read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_json_atomic(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _iter_price_items(prices: dict) -> list[tuple[str, str]]:
    raw = prices.get("items")
    result: list[tuple[str, str]] = []
    if isinstance(raw, dict):
        for item_id, info in raw.items():
            if isinstance(info, dict) and info.get("name_en"):
                result.append((str(item_id), str(info["name_en"])))
    elif isinstance(raw, list):
        for info in raw:
            if isinstance(info, dict) and info.get("id") and info.get("name_en"):
                result.append((str(info["id"]), str(info["name_en"])))
    return result


def _download_icon(session, url: str, dest: Path, headers: dict) -> bool:
    try:
        response = session.get(url, headers=headers, timeout=TIMEOUT_SECONDS)
        if response.status_code != 200:
            return False
        content = getattr(response, "content", None)
        if not isinstance(content, (bytes, bytearray)) or not content:
            return False
    except requests.RequestException:
        return False
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(dest.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(bytes(content))
        os.replace(tmp_name, dest)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        return False
    return True


def build(
    league: str,
    cache_dir: Path,
    session=None,
    sleep=time.sleep,
    language: str = "ru",
) -> dict:
    if language not in POE2DB_LANGUAGES:
        raise ValueError(f"Неизвестный язык словаря: {language}")
    spec = POE2DB_LANGUAGES[language]
    cache_dir = Path(cache_dir)
    prices = _read_json(cache_dir / _PRICES_FILE)
    names_path = cache_dir / spec["file"]
    field = spec["field"]
    extract = spec["extract"]
    icons_dir = cache_dir / _ICONS_DIR
    existing = _read_json(names_path)
    items: dict[str, dict] = {}
    raw_items = existing.get("items")
    if isinstance(raw_items, dict):
        for item_id, info in raw_items.items():
            if isinstance(info, dict) and info.get(field):
                entry = {
                    "name_en": info.get("name_en") or "",
                    field: info[field],
                }
                if info.get("icon_url"):
                    entry["icon_url"] = info["icon_url"]
                items[item_id] = entry

    price_items = _iter_price_items(prices)
    if session is None:
        session = requests.Session()
    headers = {"User-Agent": USER_AGENT}

    missing: list[tuple[str, str]] = []
    for item_id, name_en in price_items:
        entry = items.get(item_id)
        if entry is not None and entry.get(field):
            if not entry.get("name_en"):
                entry["name_en"] = name_en
            continue
        if item_id in items:
            items.pop(item_id, None)
        missing.append((item_id, name_en))

    unresolved: list[tuple[str, str]] = []
    for index, (item_id, name_en) in enumerate(missing, 1):
        clean_name = name_en.replace("'", "").replace("\u2019", "").replace(" ", "_")
        slugs = [quote(clean_name)]
        raw_slug = quote(name_en.replace(" ", "_"))
        if raw_slug not in slugs:
            slugs.append(raw_slug)
        title = None
        icon_url = None
        for slug in slugs:
            url = spec["url"].format(slug=slug)
            try:
                response = session.get(url, headers=headers, timeout=TIMEOUT_SECONDS)
                if response.status_code == 200:
                    html = _response_text(response)
                    title = extract(html)
                    if language == "ru":
                        icon_url = extract_icon_url(html)
                    if title:
                        break
            except requests.RequestException:
                title = None
        if title:
            entry = {"name_en": name_en, field: title}
            if language == "ru" and icon_url:
                entry["icon_url"] = icon_url
            items[item_id] = entry
            print(f"[{index}/{len(missing)}] {name_en} -> {title}")
        else:
            unresolved.append((item_id, name_en))
            print(f"[{index}/{len(missing)}] {name_en} -> не найдено")
        _write_json_atomic(names_path, {"items": items})
        sleep(PAUSE_SECONDS)

    if not missing:
        _write_json_atomic(names_path, {"items": items})

    translated = sum(1 for item_id, _ in price_items if items.get(item_id, {}).get(field))
    print(f"Переведено {translated} из {len(price_items)} ({language})")
    if unresolved:
        print("Без перевода:")
        for item_id, name_en in unresolved:
            print(f"  - {item_id}: {name_en}")

    if language != "ru":
        return {"items": items}

    icons_dir.mkdir(parents=True, exist_ok=True)
    icons_ok = 0
    icons_targets = 0
    for item_id, _ in price_items:
        icon_url = items.get(item_id, {}).get("icon_url")
        if not icon_url:
            continue
        icons_targets += 1
        dest = icons_dir / f"{item_id}.webp"
        if dest.exists() and dest.stat().st_size > 0:
            icons_ok += 1
            continue
        if _download_icon(session, icon_url, dest, headers):
            icons_ok += 1
            sleep(ICON_PAUSE_SECONDS)
        else:
            print(f"  иконка не скачалась: {item_id}")
    print(f"Иконок в кэше: {icons_ok} из {icons_targets} (с URL)")
    return {"items": items}


def main() -> None:
    parser = argparse.ArgumentParser(description="Сборка словарей названий предметов с poe2db.tw")
    parser.add_argument(
        "--language",
        action="append",
        choices=sorted(POE2DB_LANGUAGES),
        dest="languages",
        help="Язык словаря (можно указать несколько раз); по умолчанию все",
    )
    args = parser.parse_args()
    languages = args.languages or list(POE2DB_LANGUAGES)
    root = Path(__file__).resolve().parent.parent
    config = _read_json(root / "config.json")
    league = config.get("league") or "Conquerors of Wraeclast"
    for language in languages:
        print(f"Словарь: {language}")
        build(league, root / "cache", language=language)


if __name__ == "__main__":
    main()
