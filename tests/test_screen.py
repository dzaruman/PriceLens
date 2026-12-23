import numpy as np

from pricelens.screen import (
    crop_box,
    crop_rect_in_monitor,
    find_tooltip,
    primary_monitor_size,
    title_matches,
)


def test_find_tooltip_detects_dark_box():
    frame = np.full((200, 300, 3), 120, dtype=np.uint8)
    frame[30:150, 40:260] = 0
    rect = find_tooltip(frame)
    assert rect is not None
    x, y, w, h = rect
    assert abs(x - 40) <= 3 and abs(y - 30) <= 3 and abs(w - 220) <= 3 and abs(h - 120) <= 3


def test_find_tooltip_returns_none_on_gray_frame():
    assert find_tooltip(np.full((200, 300, 3), 120, dtype=np.uint8)) is None


def test_find_tooltip_ignores_small_dark_noise():
    frame = np.full((200, 300, 3), 120, dtype=np.uint8)
    frame[10:20, 10:20] = 0
    assert find_tooltip(frame) is None


def test_crop_box_uses_fractions_of_rect():
    frame = np.zeros((100, 100, 3), dtype=np.uint8)
    frame[20:100, 10:110] = 7
    crop = crop_box(frame, (10, 20, 100, 80), [0.0, 0.0, 0.5, 0.25])
    assert crop.shape == (20, 50, 3) and int(crop[0, 0, 0]) == 7


def test_title_matches_detects_game_window_case_insensitively():
    assert title_matches("Path of Exile 2", "Path of Exile 2") is True
    assert title_matches("PATH OF EXILE 2", "Path of Exile 2") is True
    assert title_matches("Мультитул", "Path of Exile 2") is False
    assert title_matches("", "Path of Exile 2") is False


def test_crop_rect_stays_inside_cursor_monitor():
    assert crop_rect_in_monitor((361, 333), (1500, 1000), (0, 0, 2560, 1440)) == (0, 0, 1500, 1000)
    assert crop_rect_in_monitor((2500, 1400), (1500, 1000), (0, 0, 2560, 1440)) == (1060, 440, 1500, 1000)


def test_crop_rect_applies_offset_before_clamping():
    assert crop_rect_in_monitor(
        (880, 880), (1500, 1000), (0, 0, 2560, 1440), offset=(0, -550)
    ) == (130, 0, 1500, 1000)


def test_crop_rect_on_left_monitor_does_not_cross_into_primary():
    assert crop_rect_in_monitor((-100, 600), (1500, 1000), (-1920, 209, 1920, 1080)) == (-1500, 209, 1500, 1000)


def test_primary_monitor_size_returns_positive_dimensions():
    width, height = primary_monitor_size()
    assert width > 0 and height > 0
