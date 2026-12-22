import time

from pricelens.settings_window import (
    PANEL_H,
    PANEL_W,
    TABS,
    format_fetched_at,
    interval_text,
    render_background,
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
