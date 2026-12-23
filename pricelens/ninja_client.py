import json
import os
import tempfile
import time
from pathlib import Path

import requests

from pricelens.version import __version__

USER_AGENT = f"PriceLens/{__version__} (+https://github.com/dzaruman/PriceLens)"
OVERVIEW_URL = "https://poe.ninja/poe2/api/economy/exchange/current/overview"
LEAGUES_URL = "https://poe.ninja/poe2/api/economy/leagues"
CATEGORIES = [
    "Currency",
    "Fragments",
    "Abyss",
    "UncutGems",
    "LineageSupportGems",
    "Essences",
    "SoulCores",
    "Idols",
    "Runes",
    "Ritual",
    "Expedition",
    "Delirium",
    "Breach",
    "Verisium",
    "Forgemarks",
]

_SNAPSHOT_FILE = "prices.json"
_ETAGS_FILE = "etags.json"
# Версия схемы снимка: 2 — категория предмета берётся из запрошенного типа
# (SoulCores, Idols и т. п.), а не из метаданных poe.ninja.
SNAPSHOT_VERSION = 2


def _read_json(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return None
    return data if isinstance(data, dict) else None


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


def parse_overview(data: dict, category: str) -> tuple[dict[str, dict], dict[str, float]]:
    data = data if isinstance(data, dict) else {}
    core = data.get("core") if isinstance(data.get("core"), dict) else {}
    raw_rates = core.get("rates") if isinstance(core.get("rates"), dict) else {}

    def _rate(key: str) -> float:
        try:
            value = float(raw_rates.get(key) or 0)
        except (TypeError, ValueError):
            return 0.0
        return value if value > 0 else 0.0

    rates = {"chaos_per_div": _rate("chaos"), "exalted_per_div": _rate("exalted")}

    meta: dict[str, dict] = {}
    for entry in data.get("items") or []:
        if isinstance(entry, dict) and entry.get("id"):
            meta[entry["id"]] = entry

    items: dict[str, dict] = {}
    for line in data.get("lines") or []:
        if not isinstance(line, dict):
            continue
        item_id = line.get("id")
        info = meta.get(item_id)
        if not item_id or info is None:
            continue
        raw_price = line.get("primaryValue")
        if raw_price is None:
            continue
        try:
            price = float(raw_price)
        except (TypeError, ValueError):
            continue
        if price <= 0:
            continue
        items[item_id] = {
            "id": item_id,
            "name_en": info.get("name") or "",
            "category": category,
            "image": info.get("image") or "",
            "details_id": info.get("detailsId") or "",
            "price_div": price,
        }
    return items, rates


def load_snapshot(cache_dir: str | Path) -> dict | None:
    return _read_json(Path(cache_dir) / _SNAPSHOT_FILE)


def save_snapshot(cache_dir: str | Path, snapshot: dict) -> None:
    _write_json_atomic(Path(cache_dir) / _SNAPSHOT_FILE, snapshot)


def fetch_leagues(session=None, timeout: int = 15) -> list[dict]:
    if session is None:
        session = requests.Session()
    try:
        response = session.get(LEAGUES_URL, headers={"User-Agent": USER_AGENT}, timeout=timeout)
        if response.status_code != 200:
            return []
        data = response.json()
    except (requests.RequestException, ValueError):
        return []
    if not isinstance(data, list):
        return []
    leagues: list[dict] = []
    seen: set[str] = set()
    for entry in data:
        if not isinstance(entry, dict):
            continue
        league_id = str(entry.get("id") or "").strip()
        if not league_id or league_id in seen:
            continue
        seen.add(league_id)
        name = str(entry.get("name") or "").strip() or league_id
        leagues.append({"id": league_id, "name": name})
    return leagues


def _load_etags(cache_dir: Path, league: str = "", old_league: str = "") -> dict[str, str]:
    data = _read_json(cache_dir / _ETAGS_FILE) or {}
    if data and all(isinstance(value, str) for value in data.values()):
        return dict(data) if league and league == old_league else {}
    by_league = data.get(league)
    if isinstance(by_league, dict):
        return {str(key): str(value) for key, value in by_league.items() if isinstance(value, str)}
    return {}


def _save_etags(cache_dir: Path, league: str, etags: dict[str, str]) -> None:
    data = _read_json(cache_dir / _ETAGS_FILE) or {}
    if data and all(isinstance(value, str) for value in data.values()):
        data = {}
    data = {key: value for key, value in data.items() if isinstance(value, dict)}
    data[league] = dict(etags)
    _write_json_atomic(cache_dir / _ETAGS_FILE, data)


def fetch_overview(
    session,
    league: str,
    category: str,
    etag: str | None = None,
    timeout: int = 15,
    sleep=time.sleep,
) -> tuple[int, str | None, dict | None]:
    if session is None:
        session = requests.Session()
    headers = {"User-Agent": USER_AGENT}
    if etag:
        headers["If-None-Match"] = etag
    params = {"league": league, "type": category}

    for attempt in range(2):
        try:
            response = session.get(OVERVIEW_URL, params=params, headers=headers, timeout=timeout)
        except requests.RequestException:
            return 0, None, None

        status = response.status_code
        if status == 200:
            try:
                data = response.json()
            except ValueError:
                return 0, None, None
            return 200, response.headers.get("ETag"), data
        if status == 304:
            return 304, etag, None
        if status == 429 and attempt == 0:
            retry_after = response.headers.get("Retry-After")
            try:
                delay = float(retry_after or 5)
            except (TypeError, ValueError):
                delay = 5.0
            sleep(min(max(delay, 0.0), 30.0))
            continue
        return 0, None, None
    return 0, None, None


def fetch_snapshot(
    league: str,
    cache_dir: str | Path,
    session=None,
    categories: list[str] | None = None,
    sleep=time.sleep,
) -> dict:
    cache_dir = Path(cache_dir)
    cats = list(categories) if categories else list(CATEGORIES)
    stored = load_snapshot(cache_dir)
    old_league = str(stored.get("league") or "") if isinstance(stored, dict) else ""
    old = stored if isinstance(stored, dict) and old_league == league else None
    schema_ok = bool(
        isinstance(old, dict) and old.get("version") == SNAPSHOT_VERSION
    )
    old_items = (
        old.get("items")
        if schema_ok and isinstance(old.get("items"), dict)
        else {}
    )
    old_rates = old.get("rates") if isinstance(old, dict) and isinstance(old.get("rates"), dict) else {}

    def _old_rate(key: str) -> float:
        try:
            value = float(old_rates.get(key) or 0)
        except (TypeError, ValueError):
            return 0.0
        return value if value > 0 else 0.0

    rates = {"chaos_per_div": _old_rate("chaos_per_div"), "exalted_per_div": _old_rate("exalted_per_div")}
    etags = _load_etags(cache_dir, league, old_league) if schema_ok else {}
    new_etags = dict(etags)
    items: dict[str, dict] = {}
    any_fetched = False
    any_ok = False

    if session is None:
        session = requests.Session()

    for cat in cats:
        status, etag, data = fetch_overview(session, league, cat, etag=etags.get(cat), sleep=sleep)
        if status == 200 and isinstance(data, dict):
            cat_items, cat_rates = parse_overview(data, cat)
            items.update(cat_items)
            for key in ("chaos_per_div", "exalted_per_div"):
                if cat_rates.get(key, 0) > 0:
                    rates[key] = cat_rates[key]
            if etag:
                new_etags[cat] = etag
            any_fetched = True
            any_ok = True
        else:
            if status == 304:
                any_ok = True
            for item_id, item in old_items.items():
                if isinstance(item, dict) and item.get("category") == cat:
                    items[item_id] = item

    if not any_ok:
        if old is not None:
            return old
    elif any_fetched or etags:
        _save_etags(cache_dir, league, new_etags)

    snapshot = {
        "league": league,
        "version": SNAPSHOT_VERSION,
        "fetched_at": time.time(),
        "rates": rates,
        "items": items,
    }
    save_snapshot(cache_dir, snapshot)
    return snapshot


def get_prices(
    league: str,
    cache_dir: str | Path,
    refresh_minutes: int = 10,
    session=None,
    now: float | None = None,
    fetch=fetch_snapshot,
) -> dict:
    now = time.time() if now is None else now
    old = load_snapshot(cache_dir)
    if isinstance(old, dict) and str(old.get("league") or "") != league:
        old = None
    if isinstance(old, dict):
        try:
            fetched_at = float(old.get("fetched_at"))
        except (TypeError, ValueError):
            fetched_at = None
        if fetched_at is not None:
            age = now - fetched_at
            if 0 <= age < refresh_minutes * 60:
                return old

    try:
        snapshot = fetch(league, cache_dir, session=session)
    except Exception:
        snapshot = None

    if not isinstance(snapshot, dict) or not snapshot.get("items"):
        if isinstance(old, dict):
            return old
        return {
            "league": league,
            "fetched_at": now,
            "rates": {"chaos_per_div": 0.0, "exalted_per_div": 0.0},
            "items": {},
        }

    if not snapshot.get("league"):
        snapshot["league"] = league
    return snapshot
