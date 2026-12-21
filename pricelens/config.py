import copy
import json
from pathlib import Path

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
    "ocr_language": "ru",
    "ocr_scale": 1.25,
    "fuzzy_threshold": 0.88,
    "icon_threshold": 0.55,
    "title_box": [0.06, 0.02, 0.88, 0.12],
    "icon_box": None,
    "overlay_offset": [18, 20],
    "debug": False,
    "update_enabled": True,
    "update_repo": "dzaruman/PriceLens",
    "update_check_minutes": 60,
    "update_token": "",
}


def load_config(path: str | Path) -> dict:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return copy.deepcopy(DEFAULTS)
    if not isinstance(data, dict):
        return copy.deepcopy(DEFAULTS)
    return {**copy.deepcopy(DEFAULTS), **data}
