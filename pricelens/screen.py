from __future__ import annotations

import ctypes

_SCT = None


def _get_sct():
    global _SCT
    if _SCT is None:
        import mss

        _SCT = mss.mss()
    return _SCT


def enable_dpi_awareness() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def cursor_pos() -> tuple[int, int]:
    import win32api

    x, y = win32api.GetCursorPos()
    return int(x), int(y)


def title_matches(window_title: str, title_part: str) -> bool:
    return bool(title_part) and title_part.lower() in (window_title or "").lower()


def is_game_foreground(title_part: str = "Path of Exile 2") -> bool:
    try:
        import win32gui

        return title_matches(win32gui.GetWindowText(win32gui.GetForegroundWindow()), title_part)
    except Exception:
        return False


def capture_region(left: int, top: int, width: int, height: int):
    from PIL import Image

    shot = _get_sct().grab({"left": int(left), "top": int(top), "width": int(width), "height": int(height)})
    image = Image.frombuffer("RGB", (shot.width, shot.height), shot.bgra, "raw", "BGRX", 0, 1)
    return image.copy()


def primary_monitor_size() -> tuple[int, int]:
    try:
        import win32api

        width = int(win32api.GetSystemMetrics(0))
        height = int(win32api.GetSystemMetrics(1))
        if width > 0 and height > 0:
            return width, height
    except Exception:
        pass
    try:
        monitors = _get_sct().monitors
        mon = monitors[1] if len(monitors) > 1 else monitors[0]
        return int(mon["width"]), int(mon["height"])
    except Exception:
        return 0, 0


def monitor_rect_for_point(x: int, y: int) -> tuple[int, int, int, int]:
    try:
        import win32api

        left, top, right, bottom = win32api.GetMonitorInfo(
            win32api.MonitorFromPoint((int(x), int(y)), 2)
        )["Monitor"]
        return int(left), int(top), int(right - left), int(bottom - top)
    except Exception:
        mon = _get_sct().monitors[0]
        return int(mon["left"]), int(mon["top"]), int(mon["width"]), int(mon["height"])


def crop_rect_in_monitor(
    cursor: tuple[int, int],
    size: tuple[int, int],
    monitor: tuple[int, int, int, int],
    offset: tuple[int, int] = (0, 0),
) -> tuple[int, int, int, int]:
    cx, cy = cursor
    ox, oy = offset
    cx = int(cx) + int(ox)
    cy = int(cy) + int(oy)
    w, h = size
    mon_left, mon_top, mon_w, mon_h = monitor
    left = cx - w // 2
    top = cy - h // 2
    left = max(mon_left, min(left, mon_left + mon_w - w))
    top = max(mon_top, min(top, mon_top + mon_h - h))
    return int(left), int(top), int(w), int(h)


def capture_around_cursor(
    cursor: tuple[int, int], size: tuple[int, int], offset: tuple[int, int] = (0, 0)
):
    monitor = monitor_rect_for_point(cursor[0], cursor[1])
    left, top, w, h = crop_rect_in_monitor(cursor, size, monitor, offset)
    frame = capture_region(left, top, w, h)
    return frame, (left, top)


def find_tooltip(frame_bgr):
    import cv2
    import numpy as np

    if frame_bgr is None or frame_bgr.size == 0:
        return None
    mask = np.where(frame_bgr.max(axis=2) < 48, 255, 0).astype(np.uint8)
    kernel = np.ones((15, 15), np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    best = None
    best_area = 0.0
    for cnt in contours:
        x, y, w, h = cv2.boundingRect(cnt)
        if w < 100 or h < 50:
            continue
        area = cv2.contourArea(cnt)
        if area < 3500:
            continue
        if w * h == 0 or area / float(w * h) < 0.55:
            continue
        if area > best_area:
            best_area = area
            best = (int(x), int(y), int(w), int(h))
    return best


def crop_box(frame_bgr, rect: tuple[int, int, int, int], box: list[float]):
    x, y, w, h = rect
    fx, fy, fw, fh = box
    x0 = x + int(round(fx * w))
    y0 = y + int(round(fy * h))
    x1 = x0 + int(round(fw * w))
    y1 = y0 + int(round(fh * h))
    return frame_bgr[y0:y1, x0:x1].copy()
