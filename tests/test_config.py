import json
from pricelens.config import (
    DEFAULTS,
    GAME_LANGUAGES,
    SCAN_MODES,
    load_config,
    migrate_game_language,
    migrate_scan_mode,
    save_config,
)


def test_missing_file_returns_defaults(tmp_path):
    cfg = load_config(tmp_path / "config.json")
    assert cfg == DEFAULTS


def test_defaults_include_hover_and_move_settings():
    assert DEFAULTS["capture_offset"] == [0, -550]
    assert DEFAULTS["hover_settle_ms"] == 50
    assert DEFAULTS["hide_distance"] == 24
    assert DEFAULTS["retry_ms"] == 100
    assert DEFAULTS["ocr_scale"] == 1.25
    assert DEFAULTS["ocr_scale_auto"] is True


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


def test_defaults_include_scan_settings():
    assert DEFAULTS["scan_mode"] == "hotkey"
    assert DEFAULTS["scan_hotkey"] == "Ctrl+F"
    assert DEFAULTS["mod_scan_hotkey"] == "Ctrl+Alt+F"
    assert DEFAULTS["kalguuran_hotkey"] == ""
    assert DEFAULTS["trade_cache_minutes"] == 10
    assert "trade_poesessid" not in DEFAULTS


def test_defaults_include_game_language():
    assert DEFAULTS["game_language"] == "ru"
    assert GAME_LANGUAGES == ("ru", "en")


def test_migrate_game_language_hides_chinese():
    assert migrate_game_language({"game_language": "zh"}) is True
    assert migrate_game_language({"game_language": "en"}) is False
    assert migrate_game_language({"game_language": "ru"}) is False
    assert migrate_game_language({"game_language": "xx"}) is True
    cfg = {"game_language": "zh"}
    migrate_game_language(cfg)
    assert cfg["game_language"] == "ru"


def test_only_manual_scan_mode_is_allowed():
    assert SCAN_MODES == ("hotkey",)


def test_migrate_scan_mode_forces_manual_scanning():
    cfg = {"scan_mode": "hover", "scan_hotkey": "F8"}
    assert migrate_scan_mode(cfg) is True
    assert cfg["scan_mode"] == "hotkey"
    assert cfg["scan_hotkey"] == "F8"
    assert migrate_scan_mode(cfg) is False


def test_save_config_roundtrip(tmp_path):
    p = tmp_path / "config.json"
    cfg = load_config(p)
    cfg["scan_mode"] = "hotkey"
    cfg["scan_hotkey"] = "Ctrl+Shift+X"
    assert save_config(p, cfg) is True
    loaded = load_config(p)
    assert loaded["scan_mode"] == "hotkey"
    assert loaded["scan_hotkey"] == "Ctrl+Shift+X"
    assert loaded["ocr_scale"] == DEFAULTS["ocr_scale"]


def test_save_config_returns_false_when_path_unwritable(tmp_path):
    p = tmp_path / "missing_dir" / "config.json"
    assert save_config(p, {"scan_mode": "hotkey"}) is False
