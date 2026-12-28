import copy
import json
from pathlib import Path

SCAN_MODES = ("hotkey",)
GAME_LANGUAGES = ("ru", "en")

DEFAULTS = {
    "league": "Conquerors of Wraeclast",
    "game_title": "Path of Exile 2",
    "refresh_minutes": 10,
    "poll_ms": 150,
    "idle_poll_ms": 450,
    "recheck_ms": 400,
    "tooltip_absence_ms": 250,
    "hover_settle_ms": 50,
    "hide_distance": 24,
    "retry_ms": 100,
    "capture_size": [1500, 1000],
    "capture_offset": [0, -550],
    "game_language": "ru",
    "ocr_scale": 1.25,
    "ocr_scale_auto": True,
    "fuzzy_threshold": 0.88,
    "icon_threshold": 0.55,
    "title_box": [0.06, 0.02, 0.88, 0.12],
    "icon_box": None,
    "overlay_offset": [18, 20],
    "scan_mode": "hotkey",
    "scan_hotkey": "Ctrl+F",
    "mod_scan_hotkey": "Ctrl+Alt+F",
    "kalguuran_hotkey": "",
    "trade_cache_minutes": 10,
    "debug": False,
    "update_enabled": True,
    "update_repo": "dzaruman/PriceLens",
    "update_check_minutes": 60,
    "update_token": "",
}


def migrate_scan_mode(cfg: dict) -> bool:
    if not isinstance(cfg, dict):
        return False
    if cfg.get("scan_mode") in SCAN_MODES:
        return False
    cfg["scan_mode"] = "hotkey"
    return True


def migrate_game_language(cfg: dict) -> bool:
    if not isinstance(cfg, dict):
        return False
    if cfg.get("game_language") in GAME_LANGUAGES:
        return False
    cfg["game_language"] = "ru"
    return True


def load_config(path: str | Path) -> dict:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return copy.deepcopy(DEFAULTS)
    if not isinstance(data, dict):
        return copy.deepcopy(DEFAULTS)
    merged = {**copy.deepcopy(DEFAULTS), **data}
    # Авторизация trade2 по POESESSID удалена — не храним старый сессионный cookie.
    merged.pop("trade_poesessid", None)
    return merged


def save_config(path: str | Path, data: dict) -> bool:
    try:
        target = Path(path)
        tmp = target.with_name(target.name + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(target)
        return True
    except (OSError, TypeError, ValueError):
        return False
