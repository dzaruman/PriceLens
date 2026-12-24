"""Подтягивание русских названий новых предметов с poe2db во время обновления цен.

Если poe.ninja добавил предмет в снимок цен, а в cache/ru_names.json его ещё нет,
приложение само запрашивает название с poe2db.tw/ru и сохраняет его вместе с иконкой,
чтобы новые предметы не пропускались при прайс-чеке до выхода следующего релиза.
"""

import json
import os
import re
import tempfile
import time
from pathlib import Path
from urllib.parse import quote

import requests

from pricelens.dictionary import extract_title
from pricelens.version import __version__

USER_AGENT = f"PriceLens/{__version__} (+https://github.com/dzaruman/PriceLens)"
POE2DB_RU_URL = "https://poe2db.tw/ru/{slug}"
TIMEOUT_SECONDS = 10
PAUSE_SECONDS = 0.15
_ICON_PAUSE_SECONDS = 0.05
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


def name_slugs(name_en: str) -> list[str]:
    clean_name = name_en.replace("'", "").replace("\u2019", "").replace(" ", "_")
    slugs = [quote(clean_name)]
    raw_slug = quote(name_en.replace(" ", "_"))
    if raw_slug not in slugs:
        slugs.append(raw_slug)
    return slugs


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
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _download_icon(session, url: str, dest: Path, headers: dict, timeout: int = TIMEOUT_SECONDS) -> bool:
    if dest.exists() and dest.stat().st_size > 0:
        return True
    try:
        response = session.get(url, headers=headers, timeout=timeout)
        if getattr(response, "status_code", 0) != 200:
            return False
        content = getattr(response, "content", None)
        if not isinstance(content, (bytes, bytearray)) or not content:
            return False
    except requests.RequestException:
        return False
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(dest.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(bytes(content))
        os.replace(tmp_name, dest)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        return False
    return True


def sync_missing_names(
    cache_dir: str | Path,
    items: dict,
    attempted: set[str] | None = None,
    session=None,
    sleep=time.sleep,
    timeout: int = TIMEOUT_SECONDS,
) -> int:
    """Добавляет в ru_names.json названия предметов из items, которых там ещё нет.

    Возвращает число добавленных названий. Неудачные попытки запоминаются в attempted,
    чтобы не дёргать poe2db повторно на каждом обновлении цен.
    """
    cache_dir = Path(cache_dir)
    names_path = cache_dir / "ru_names.json"
    raw = _read_json(names_path)
    raw_items = raw.get("items")
    names: dict = dict(raw_items) if isinstance(raw_items, dict) else {}
    if attempted is None:
        attempted = set()

    todo: list[tuple[str, str]] = []
    for item_id, info in (items or {}).items():
        if not isinstance(item_id, str) or not isinstance(info, dict):
            continue
        if item_id in attempted:
            continue
        name_en = str(info.get("name_en") or "").strip()
        if not name_en:
            continue
        entry = names.get(item_id)
        if isinstance(entry, dict) and entry.get("name_ru"):
            continue
        todo.append((item_id, name_en))

    if not todo:
        return 0

    if session is None:
        session = requests.Session()
    headers = {"User-Agent": USER_AGENT}
    added = 0
    for item_id, name_en in todo:
        attempted.add(item_id)
        title = None
        icon_url = None
        for slug in name_slugs(name_en):
            url = POE2DB_RU_URL.format(slug=slug)
            try:
                response = session.get(url, headers=headers, timeout=timeout)
            except requests.RequestException:
                continue
            if getattr(response, "status_code", 0) == 200:
                html = _response_text(response)
                title = extract_title(html)
                if title:
                    icon_url = extract_icon_url(html)
                    break
            sleep(PAUSE_SECONDS)
        if not title:
            continue
        entry = dict(names[item_id]) if isinstance(names.get(item_id), dict) else {}
        entry["name_en"] = name_en
        entry["name_ru"] = title
        if icon_url:
            entry["icon_url"] = icon_url
        names[item_id] = entry
        _write_json_atomic(names_path, {"items": names})
        added += 1
        icon_dest = cache_dir / "icons" / f"{item_id}.webp"
        icon_ok = bool(
            icon_url
            and _download_icon(session, icon_url, icon_dest, headers, timeout)
        )
        if not icon_ok:
            image_url = str((items.get(item_id) or {}).get("image") or "").strip()
            if image_url:
                icon_ok = _download_icon(session, image_url, icon_dest, headers, timeout)
        if icon_ok:
            sleep(_ICON_PAUSE_SECONDS)
    return added
