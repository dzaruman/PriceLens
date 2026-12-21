import json
from pricelens.config import DEFAULTS, load_config


def test_missing_file_returns_defaults(tmp_path):
    cfg = load_config(tmp_path / "config.json")
    assert cfg == DEFAULTS


def test_defaults_include_hover_and_move_settings():
    assert DEFAULTS["hover_settle_ms"] == 50
    assert DEFAULTS["hide_distance"] == 24
    assert DEFAULTS["retry_ms"] == 100
    assert DEFAULTS["ocr_scale"] == 1.25


def test_defaults_include_update_settings():
    assert DEFAULTS["update_enabled"] is True
    assert DEFAULTS["update_repo"] == "dzaruman/PriceLens"
    assert DEFAULTS["update_check_minutes"] == 60
    assert DEFAULTS["update_token"] == ""


def test_file_overrides_merge_with_defaults(tmp_path):
    p = tmp_path / "config.json"
    p.write_text(json.dumps({"league": "Standard"}), encoding="utf-8")
    cfg = load_config(p)
    assert cfg["league"] == "Standard"
    assert cfg["poll_ms"] == DEFAULTS["poll_ms"]


def test_corrupt_file_returns_defaults(tmp_path):
    p = tmp_path / "config.json"
    p.write_text("{not json", encoding="utf-8")
    assert load_config(p) == DEFAULTS
