from PIL import Image, ImageChops

from pricelens.overlay import (
    ARROW_SIZE,
    DETAIL_FG,
    DETAIL_SIZE,
    LINK_FG,
    PANEL_BORDER,
    SHADOW_PAD,
    _premultiply,
    compute_cursor_position,
    compute_cursor_position_outside_inventory,
    compute_position,
    footer_row_color,
    format_label,
    format_title,
    render_panel,
    split_label,
)

SCREEN = (0, 0, 1920, 1080)


def test_position_prefers_right_of_tooltip():
    assert compute_position((500, 300, 200, 100), (180, 50), SCREEN) == (708, 300)


def test_position_flips_left_when_no_room_on_right():
    assert compute_position((1750, 300, 150, 100), (180, 50), SCREEN) == (1562, 300)


def test_position_clamps_vertically_near_bottom_edge():
    x, y = compute_position((500, 1040, 200, 80), (180, 50), SCREEN)
    assert x == 708 and y == 1030


def test_position_respects_second_monitor_origin():
    screen2 = (2048, 0, 1920, 1080)
    assert compute_position((2100, 300, 200, 100), (180, 50), screen2)[0] == 2308


def test_format_label_contains_name_and_price():
    assert format_label("Orb of Chance · Сфера удачи", "1.73 Chaos Orb") == "Orb of Chance · Сфера удачи\n1.73 Chaos Orb"


def test_format_title_combines_english_and_russian_names():
    assert format_title("Orb of Chance", "Сфера удачи") == "Orb of Chance\nСфера удачи"
    assert format_title("Сфера удачи", "Сфера удачи") == "Сфера удачи"
    assert format_title(None, "Сфера удачи") == "Сфера удачи"
    assert format_title("Orb of Chance", None) == "Orb of Chance"
    assert format_title("", "") == ""


def test_format_title_uses_selected_language_with_fallback():
    assert format_title("Orb of Chance", "Сфера удачи", "ru") == "Сфера удачи"
    assert format_title("Orb of Chance", "Сфера удачи", "en") == "Orb of Chance"
    assert format_title("Orb of Chance", None, "ru") == "Orb of Chance"
    assert format_title(None, "Сфера удачи", "en") == "Сфера удачи"


def test_cursor_position_places_plate_left_below_cursor_like_reference():
    assert compute_cursor_position((1280, 700), (180, 50), (0, 0, 2560, 1440)) == (1082, 720)


def test_cursor_position_flips_right_when_no_room_on_left():
    assert compute_cursor_position((100, 300), (180, 50), (0, 0, 1920, 1080)) == (118, 320)


def test_cursor_position_clamps_to_monitor_edges():
    assert compute_cursor_position((2550, 1430), (180, 50), (0, 0, 2560, 1440)) == (2352, 1390)
    assert compute_cursor_position((10, 10), (180, 50), (0, 0, 2560, 1440)) == (28, 30)


def test_cursor_position_on_left_monitor_negative_coords():
    assert compute_cursor_position((-1000, 600), (180, 50), (-1920, 209, 1920, 1080)) == (-1198, 620)


def test_mod_menu_position_shifts_left_of_inventory_when_cursor_over_inventory():
    # Инвентарь PoE 2 на 2560x1440 начинается примерно на x=1696.
    x, y = compute_cursor_position_outside_inventory((2000, 600), (500, 700), (0, 0, 2560, 1440))
    assert x == 1184
    assert x + 500 == 1684
    # Окно поднимается на 25% высоты экрана: 600 + 20 - 360 = 260.
    assert y == 260


def test_mod_menu_position_keeps_left_of_cursor_outside_inventory():
    assert compute_cursor_position_outside_inventory((900, 300), (500, 700), (0, 0, 2560, 1440)) == (382, 0)
    assert compute_cursor_position_outside_inventory((100, 600), (500, 700), (0, 0, 1920, 1080)) == (118, 350)


def test_render_panel_has_reference_style_and_respects_scale():
    small = render_panel("Сфера возвышения", "0.48 сфер возвышения", "Conquerors of Wraeclast", ["1 Божественная сфера = 24.8 Сферы хаоса", "1 Сфера хаоса = 12.03 Сферы возвышения"])
    big = render_panel("Сфера возвышения", "0.48 сфер возвышения", "Conquerors of Wraeclast", ["1 Божественная сфера = 24.8 Сферы хаоса", "1 Сфера хаоса = 12.03 Сферы возвышения"], scale=2.0)
    assert small.width >= 180
    assert big.width > small.width and big.height > small.height
    assert small.getpixel((0, 0))[3] == 0
    assert small.getpixel((small.width // 2, small.height // 2))[3] > 0
    border = small.getpixel((small.width // 2, SHADOW_PAD))
    assert all(abs(border[i] - PANEL_BORDER[i]) <= 30 for i in range(3))
    assert border[3] > 180
    assert render_panel("X", "Y", "", []).width >= 180


def test_split_label_keeps_multiline_title_and_last_line_as_price():
    label = format_label("Orb of Chance\nСфера удачи", "1.73 Chaos Orb")
    assert label == "Orb of Chance\nСфера удачи\n1.73 Chaos Orb"
    assert split_label(label) == ("Orb of Chance\nСфера удачи", "1.73 Chaos Orb")
    assert split_label("Только название") == ("Только название", "")


def test_render_panel_accepts_multiline_title_and_centers_lines():
    one = render_panel("Orb of Chance", "1.73 Chaos Orb", "Conquerors of Wraeclast", ["1 Божественная сфера = 24.8 Сферы хаоса"])
    two = render_panel("Orb of Chance\nСфера удачи", "1.73 Chaos Orb", "Conquerors of Wraeclast", ["1 Божественная сфера = 24.8 Сферы хаоса"])
    assert two.height > one.height
    assert two.width >= one.width


def test_render_panel_shrinks_when_no_detail_or_links():
    bare = render_panel("X", "Y")
    full = render_panel("X", "Y", "poe.ninja", ["1 Сфера хаоса = 12.03 Сферы возвышения"])
    assert full.height > bare.height


def test_render_panel_version_in_bottom_right_corner_and_update_arrow():
    assert ARROW_SIZE == DETAIL_SIZE + 2.0
    args = ("Void Flux\nПустотный расплав", "3.48 Chaos Orb", "Conquerors of Wraeclast", ['Прайс обновлен - "02:09"'])
    no_version = render_panel(*args)
    base = render_panel(*args, version="0.1.25")
    updated = render_panel(*args, version="0.1.25", update_available=True)
    version_diff = ImageChops.difference(base, no_version).getbbox()
    assert version_diff is not None
    assert version_diff[0] > base.width // 2
    assert version_diff[1] > base.height // 2
    arrow_diff = ImageChops.difference(updated, base).getbbox()
    assert arrow_diff is not None
    assert arrow_diff[0] > base.width // 2
    assert arrow_diff[1] > base.height // 2


def test_updated_price_row_uses_same_color_as_version():
    assert footer_row_color("Conquerors of Wraeclast", 0) == DETAIL_FG
    assert footer_row_color("1 Божественная сфера = 27.23 Сферы хаоса", 1) == LINK_FG
    assert footer_row_color('Прайс обновлен - "02:09"', 3) == DETAIL_FG
    assert footer_row_color('Prices updated - "02:09"', 3) == DETAIL_FG
    assert footer_row_color('價格已更新 - "02:09"', 3) == DETAIL_FG


def test_render_panel_draws_currency_icon_in_well():
    plain = render_panel("Divine Orb", "1 Divine Orb")
    red = Image.new("RGBA", (64, 64), (255, 0, 0, 255))
    with_icon = render_panel("Divine Orb", "1 Divine Orb", icon=red)
    assert with_icon.size == plain.size
    sample = (SHADOW_PAD + 55, SHADOW_PAD + 55)
    assert with_icon.getpixel(sample)[0] > 200
    assert plain.getpixel(sample)[0] < 120


def test_premultiply_returns_bgra_bytes_with_scaled_color():
    image = render_panel("Т", "Ц")
    raw = _premultiply(image)
    assert len(raw) == image.width * image.height * 4
    a = image.getpixel((image.width // 2, image.height // 2))[3]
    offset = ((image.height // 2) * image.width + image.width // 2) * 4
    assert raw[offset + 3] == a
    assert raw[offset] <= image.getpixel((image.width // 2, image.height // 2))[2]
