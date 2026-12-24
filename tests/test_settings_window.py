import time

from pricelens.settings_window import (
    GAME_LANGUAGE_OPTIONS,
    PANEL_H,
    PANEL_W,
    REFRESH_INTERVAL_OPTIONS,
    TABS,
    format_fetched_at,
    interval_text,
    league_options,
    render_background,
    update_button_action,
)


def test_tabs_order_and_titles():
    assert TABS == (
        ("scan", "Сканирование"),
        ("prices", "Цены"),
        ("updates", "Обновления"),
        ("about", "О программе"),
    )


def test_interval_text_plural_forms():
    assert interval_text(10) == "каждые 10 минут"
    assert interval_text(1) == "каждую минуту"
    assert interval_text(2) == "каждые 2 минуты"
    assert interval_text(5) == "каждые 5 минут"
    assert interval_text(21) == "каждую 21 минуту"
    assert interval_text(11) == "каждые 11 минут"
    assert interval_text(0) == "вручную"
    assert interval_text(None) == "вручную"


def test_format_fetched_at():
    assert format_fetched_at(0) == "ещё не обновлялось"
    assert format_fetched_at(None) == "ещё не обновлялось"
    assert format_fetched_at("abc") == "—"
    now_text = format_fetched_at(time.time())
    assert now_text.startswith("сегодня, ")
    old = format_fetched_at(1577836800)
    assert ":" in old and not old.startswith("сегодня")


def test_render_background_matches_panel_size_and_transparency():
    image = render_background("0.1.32", 1.0)
    assert image.mode == "RGBA"
    assert image.size == (PANEL_W, PANEL_H)
    assert image.getpixel((0, 0))[3] == 0
    assert image.getpixel((PANEL_W // 2, PANEL_H // 2))[3] >= 250


def test_render_background_scales():
    image = render_background("0.1.32", 1.25)
    assert image.size == (round(PANEL_W * 1.25), round(PANEL_H * 1.25))


def test_game_language_options_hide_chinese():
    assert GAME_LANGUAGE_OPTIONS == (("ru", "Русский"), ("en", "English"))


def test_league_options_uses_fetched_leagues_and_keeps_current():
    state = {
        "league": "HC Conquerors of Wraeclast",
        "leagues": [
            {"id": "Conquerors of Wraeclast", "name": "Conquerors of Wraeclast"},
            {"id": "Standard", "name": "Standard"},
            {"id": "Standard", "name": "Duplicate"},
            {"id": "", "name": "Bad"},
            "garbage",
        ],
    }
    assert league_options(state) == [
        ("Conquerors of Wraeclast", "Conquerors of Wraeclast"),
        ("Standard", "Standard"),
        ("HC Conquerors of Wraeclast", "HC Conquerors of Wraeclast"),
        ("Hardcore", "Hardcore"),
        ("Early Access", "Early Access"),
    ]


def test_league_options_falls_back_without_network_list():
    assert league_options({"league": "Conquerors of Wraeclast"}) == [
        ("Conquerors of Wraeclast", "Conquerors of Wraeclast"),
        ("Standard", "Standard"),
        ("Hardcore", "Hardcore"),
        ("Early Access", "Early Access"),
    ]
    assert league_options({"league": "", "leagues": []}) == [
        ("Standard", "Standard"),
        ("Hardcore", "Hardcore"),
        ("Early Access", "Early Access"),
    ]


def test_update_button_action_offer_install_when_update_available():
    assert update_button_action(
        {
            "update_available": True,
            "latest_version": "0.1.46",
            "update_status": "",
            "update_busy": False,
        }
    ) == ("Обновить до v0.1.46 и перезапустить", "apply")
    assert update_button_action(
        {"update_available": False, "latest_version": "", "update_status": "", "update_busy": False}
    ) == ("Проверить обновления", "check")
    assert update_button_action(
        {"update_available": False, "update_status": "Проверяю обновления…", "update_busy": False}
    ) == ("Проверяю…", "busy")
    assert update_button_action(
        {
            "update_available": True,
            "latest_version": "0.1.46",
            "update_status": "Скачивание обновления v0.1.46…",
            "update_busy": True,
        }
    ) == ("Обновление…", "busy")
    assert update_button_action(
        {
            "updates_enabled": False,
            "update_available": True,
            "latest_version": "0.1.46",
            "update_status": "",
            "update_busy": False,
        }
    ) == ("Проверка обновлений выключена", "disabled")


def test_refresh_interval_options_cover_default_and_manual():
    values = [value for value, _label, _width in REFRESH_INTERVAL_OPTIONS]
    assert 0 in values
    assert 10 in values
    assert values == sorted(values)
    assert len(set(values)) == len(values)
    total = sum(width for _v, _l, width in REFRESH_INTERVAL_OPTIONS) + 4 * (len(REFRESH_INTERVAL_OPTIONS) - 1)
    assert total <= (583 - 175)
