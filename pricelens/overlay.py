import ctypes
from ctypes import wintypes

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

PANEL_FILL_TOP = (20, 28, 35, 248)
PANEL_FILL_BOTTOM = (8, 13, 18, 248)
PANEL_FILL = PANEL_FILL_BOTTOM
PANEL_BORDER = (171, 134, 80, 255)
INNER_BORDER = (96, 77, 46, 150)
CHAMFER_HIGHLIGHT = (232, 198, 132, 255)
NAME_FG = (214, 180, 112, 255)
PRICE_FG = (247, 232, 197, 255)
DETAIL_FG = (141, 131, 116, 255)
LINK_FG = (199, 183, 155, 255)
DIVIDER_FG = (128, 102, 60, 200)
WELL_FILL = (0, 0, 0, 95)
WELL_BORDER = (133, 105, 58, 190)
WELL_INNER = (70, 56, 33, 160)

NAME_FONTS = (
    r"C:\Windows\Fonts\pala.ttf",
    r"C:\Windows\Fonts\georgia.ttf",
    r"C:\Windows\Fonts\segoeui.ttf",
)
PRICE_FONTS = (
    r"C:\Windows\Fonts\palab.ttf",
    r"C:\Windows\Fonts\georgiab.ttf",
    r"C:\Windows\Fonts\segoeuib.ttf",
)
DETAIL_FONTS = (
    r"C:\Windows\Fonts\segoeui.ttf",
    r"C:\Windows\Fonts\arial.ttf",
)

SCALE = 1.0
NAME_SIZE = 15.2
PRICE_SIZE = 25.5
DETAIL_SIZE = 9.5
LINK_SIZE = 10.2
ARROW_SIZE = DETAIL_SIZE + 2.0
PAD_X = 18
PAD_Y = 15
TEXT_LEFT = 77
ICON_CX = 43
ICON_CY = 43
ICON_RADIUS = 25
ICON_SIZE = 42
HEADER_DIVIDER_Y = 80
FOOTER_TOP = 88
FOOTER_TOP_OFFSET = FOOTER_TOP - HEADER_DIVIDER_Y
DIVIDER_GAP = 9.5
FOOTER_STEP = 2.5
TITLE_LINE_SPACING = 1.12
PRICE_GAP = 1.5
BOTTOM_PAD = 14
RIGHT_PAD = 18
CHAMFER = 9
BORDER_WIDTH = 1.7
TITLE_TRACKING = 0.25
MIN_WIDTH = 300
SHADOW_PAD = 14
SHADOW_BLUR = 4.5
SHADOW_OFFSET = 3
SUPERSAMPLE = 3
RADIUS = 7

BG_OUTER = "#010203"
BG_PANEL = "#12141c"
FG_TEXT = "#e8d8a8"
FONT = ("Segoe UI", 11, "bold")


def _load_font(candidates, size):
    for path in candidates:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def _chamfer_points(width, height, cut):
    return [
        (cut, 0),
        (width - cut, 0),
        (width, cut),
        (width, height - cut),
        (width - cut, height),
        (cut, height),
        (0, height - cut),
        (0, cut),
    ]


def _vertical_gradient(size, top, bottom):
    w, h = size
    ramp = Image.linear_gradient("L").resize((w, h))
    return Image.composite(Image.new("RGBA", size, bottom), Image.new("RGBA", size, top), ramp)


def _tracked_width(draw, text, font, tracking):
    return draw.textlength(text, font=font) + tracking * max(0, len(text) - 1)


def _draw_tracked(draw, x, y, text, font, fill, tracking):
    if not tracking:
        draw.text((x, y), text, font=font, fill=fill, anchor="la")
        return
    cx = x
    for ch in text:
        draw.text((cx, y), ch, font=font, fill=fill, anchor="la")
        cx += draw.textlength(ch, font=font) + tracking


def _coerce_icon(icon):
    if icon is None:
        return None
    if isinstance(icon, Image.Image):
        return icon.convert("RGBA")
    try:
        with Image.open(icon) as img:
            return img.convert("RGBA")
    except Exception:
        return None


UPDATED_PRICE_PREFIX = "Прайс обновлен"
UPDATED_PRICE_PREFIXES = (UPDATED_PRICE_PREFIX, "Prices updated", "價格已更新")


def footer_row_color(text: str, index: int):
    if index == 0 or str(text).startswith(UPDATED_PRICE_PREFIXES):
        return DETAIL_FG
    return LINK_FG


def _draw_diamond(draw, cx, cy, radius, fill):
    draw.polygon(
        [(cx, cy - radius), (cx + radius, cy), (cx, cy + radius), (cx - radius, cy)],
        fill=fill,
    )


def render_panel(
    title: str,
    price: str,
    detail: str = "",
    links=None,
    scale: float = SCALE,
    icon=None,
    version: str = "",
    update_available: bool = False,
) -> Image.Image:
    scale = float(scale or 1.0)
    u = SUPERSAMPLE * scale

    def P(value: float) -> int:
        return int(round(value * u))

    title_font = _load_font(NAME_FONTS, max(10, P(NAME_SIZE)))
    price_font = _load_font(PRICE_FONTS, max(12, P(PRICE_SIZE)))
    detail_font = _load_font(DETAIL_FONTS, max(8, P(DETAIL_SIZE)))
    link_font = _load_font(DETAIL_FONTS, max(8, P(LINK_SIZE)))
    arrow_font = _load_font(DETAIL_FONTS, max(8, P(ARROW_SIZE)))
    probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    tracking = TITLE_TRACKING * u

    extra = [line for line in (detail, *(links or [])) if line]
    rows = []
    if extra:
        rows.append((extra[0], detail_font, footer_row_color(extra[0], 0)))
        rows += [
            (line, link_font, footer_row_color(line, index))
            for index, line in enumerate(extra[1:], start=1)
        ]

    version_label = f"PriceLens v{version}" if version else ""
    arrow_label = "↑+" if (version_label and update_available) else ""
    version_w = 0.0
    if version_label:
        version_w = probe.textlength(version_label, font=detail_font) / u
        if arrow_label:
            version_w += probe.textlength(" " + arrow_label, font=arrow_font) / u

    title_lines = [line.strip() for line in str(title).replace("\r", "\n").split("\n") if line.strip()] or [""]
    title_line_heights = [sum(title_font.getmetrics()) / u for _line in title_lines]
    title_line_ws = [_tracked_width(probe, line, title_font, tracking) / u for line in title_lines]
    price_w = probe.textlength(price, font=price_font) / u
    center_w = max(max(title_line_ws), price_w)
    footer_w = max((probe.textlength(text, font=font) / u for text, font, _c in rows), default=0.0)
    width = max(MIN_WIDTH, TEXT_LEFT + center_w + RIGHT_PAD, PAD_X * 2 + footer_w)
    if version_label:
        if rows:
            last_row_w = probe.textlength(rows[-1][0], font=rows[-1][1]) / u
            width = max(width, PAD_X * 2 + last_row_w + 16 + version_w)
        else:
            width = max(width, PAD_X * 2 + version_w)
    W = int(round(width))

    title_ys = []
    title_y = PAD_Y
    for h in title_line_heights:
        title_ys.append(title_y)
        title_y += h * TITLE_LINE_SPACING
    price_y = title_y + PRICE_GAP
    header_bottom = price_y + PRICE_SIZE * 1.22
    divider_y = max(HEADER_DIVIDER_Y, header_bottom + DIVIDER_GAP)
    footer_top = divider_y + FOOTER_TOP_OFFSET
    header_extra = footer_top - FOOTER_TOP

    row_heights = [sum(font.getmetrics()) / u for _text, font, _color in rows]
    row_ys = []
    y_cursor = footer_top
    for h in row_heights:
        row_ys.append(y_cursor)
        y_cursor += h + FOOTER_STEP
    version_h = sum(detail_font.getmetrics()) / u if version_label else 0.0
    version_y = row_ys[-1] if rows else footer_top
    if rows:
        H = int(round(y_cursor - FOOTER_STEP + BOTTOM_PAD))
        if version_label:
            H = max(H, int(round(version_y + max(row_heights[-1], version_h) + BOTTOM_PAD)))
    else:
        H = int(round(footer_top + version_h + BOTTOM_PAD)) if version_label else int(round(divider_y + 12))

    panel = Image.new("RGBA", (P(W), P(H)), (0, 0, 0, 0))
    mask = Image.new("L", panel.size, 0)
    outer_pts = [(P(x), P(y)) for x, y in _chamfer_points(W, H, CHAMFER)]
    ImageDraw.Draw(mask).polygon(outer_pts, fill=255)
    panel.paste(_vertical_gradient(panel.size, PANEL_FILL_TOP, PANEL_FILL_BOTTOM), (0, 0), mask)

    sheen = Image.new("RGBA", panel.size, (0, 0, 0, 0))
    ImageDraw.Draw(sheen, "RGBA").rectangle([0, 0, P(W), P(divider_y - 36)], fill=(94, 122, 140, 26))
    sheen = sheen.filter(ImageFilter.GaussianBlur(P(10)))
    sheen.putalpha(ImageChops.multiply(sheen.getchannel("A"), mask))
    panel.alpha_composite(sheen)

    if rows:
        foot = Image.new("RGBA", panel.size, (0, 0, 0, 0))
        ImageDraw.Draw(foot, "RGBA").rectangle([0, P(divider_y), P(W), P(H)], fill=(0, 0, 0, 60))
        foot.putalpha(ImageChops.multiply(foot.getchannel("A"), mask))
        panel.alpha_composite(foot)

    draw = ImageDraw.Draw(panel, "RGBA")
    draw.line(outer_pts + [outer_pts[0]], fill=PANEL_BORDER, width=max(1, P(BORDER_WIDTH)), joint="curve")

    inset = 4
    inner_pts = [(P(x + inset), P(y + inset)) for x, y in _chamfer_points(W - inset * 2, H - inset * 2, CHAMFER - 2)]
    draw.line(inner_pts + [inner_pts[0]], fill=INNER_BORDER, width=max(1, P(1.0)))

    c = CHAMFER - 1
    accent_w = max(2, P(2.0))
    for x0, y0, x1, y1 in (
        (c + 1, 1, 1, c + 1),
        (W - c - 1, 1, W - 1, c + 1),
        (c + 1, H - 1, 1, H - c - 1),
        (W - c - 1, H - 1, W - 1, H - c - 1),
    ):
        draw.line([(P(x0), P(y0)), (P(x1), P(y1))], fill=CHAMFER_HIGHLIGHT, width=accent_w)

    cx, cy, r = ICON_CX, ICON_CY, ICON_RADIUS
    draw.ellipse(
        [P(cx - r), P(cy - r), P(cx + r), P(cy + r)],
        fill=WELL_FILL,
        outline=WELL_BORDER,
        width=max(1, P(1.2)),
    )
    inner_r = r - 3
    draw.ellipse(
        [P(cx - inner_r), P(cy - inner_r), P(cx + inner_r), P(cy + inner_r)],
        outline=WELL_INNER,
        width=max(1, P(1.0)),
    )
    icon_img = _coerce_icon(icon)
    if icon_img is not None:
        size = P(ICON_SIZE)
        resized = icon_img.resize((size, size), Image.LANCZOS)
        panel.alpha_composite(resized, (P(cx - ICON_SIZE / 2), P(cy - ICON_SIZE / 2)))
    else:
        _draw_diamond(draw, P(cx), P(cy), P(7), (170, 138, 86, 200))

    header_center = P((TEXT_LEFT + W - RIGHT_PAD) / 2)
    for line, line_w_px, y in zip(title_lines, [_tracked_width(draw, l, title_font, tracking) for l in title_lines], title_ys):
        _draw_tracked(draw, header_center - line_w_px / 2, P(y), line, title_font, NAME_FG, tracking)
    price_x = header_center - draw.textlength(price, font=price_font) / 2
    draw.text((price_x, P(price_y)), price, font=price_font, fill=PRICE_FG, anchor="la")

    dy = P(divider_y)
    line_w = max(1, P(1.0))
    gap = P(9)
    half = P(W / 2)
    draw.line([(P(PAD_X), dy), (half - gap, dy)], fill=DIVIDER_FG, width=line_w)
    draw.line([(half + gap, dy), (P(W - PAD_X), dy)], fill=DIVIDER_FG, width=line_w)
    _draw_diamond(draw, half, dy, P(3.6), (206, 166, 96, 255))
    _draw_diamond(draw, half - P(12), dy, P(1.5), (150, 124, 76, 255))
    _draw_diamond(draw, half + P(12), dy, P(1.5), (150, 124, 76, 255))

    for (text, font, color), y in zip(rows, row_ys):
        draw.text((P(PAD_X), P(y)), text, font=font, fill=color, anchor="la")

    if version_label:
        vy = P(version_y)
        right = P(W - PAD_X)
        if arrow_label:
            arrow_text = " " + arrow_label
            arrow_w = draw.textlength(arrow_text, font=arrow_font)
            draw.text((right - arrow_w, vy), arrow_text, font=arrow_font, fill=NAME_FG, anchor="la")
            right -= arrow_w
        draw.text(
            (right - draw.textlength(version_label, font=detail_font), vy),
            version_label,
            font=detail_font,
            fill=DETAIL_FG,
            anchor="la",
        )

    panel.putalpha(ImageChops.multiply(panel.getchannel("A"), mask))

    full_w = W + SHADOW_PAD * 2
    full_h = H + SHADOW_PAD * 2
    full = Image.new("RGBA", (P(full_w), P(full_h)), (0, 0, 0, 0))
    full.alpha_composite(panel, (P(SHADOW_PAD), P(SHADOW_PAD)))
    alpha = full.getchannel("A")
    blur = alpha.filter(ImageFilter.GaussianBlur(P(SHADOW_BLUR)))
    blurred = blur.point(lambda a: 0 if a < 6 else int(a * 0.62))
    shadow = Image.new("RGBA", full.size, (0, 0, 0, 0))
    shadow_alpha = Image.new("L", full.size, 0)
    shadow_alpha.paste(blurred, (0, P(SHADOW_OFFSET)))
    shadow.putalpha(shadow_alpha)
    full = Image.alpha_composite(shadow, full)
    out_size = (max(1, int(round(full_w * scale))), max(1, int(round(full_h * scale))))
    return full.resize(out_size, Image.LANCZOS)


def compute_cursor_position(
    cursor: tuple[int, int],
    size: tuple[int, int],
    screen: tuple[int, int, int, int],
    offset: tuple[int, int] = (18, 20),
) -> tuple[int, int]:
    cx, cy = cursor
    w, h = size
    sx, sy, sw, sh = screen
    ox, oy = offset
    x = cx - w - ox
    if x < sx + ox:
        x = cx + ox
    x = max(sx, min(x, sx + sw - w))
    y = max(sy, min(cy + oy, sy + sh - h))
    return int(x), int(y)


# Панель инвентаря/сундука в PoE 2 прижата к правому краю экрана и занимает
# примерно 60% его высоты по ширине.
INVENTORY_PANEL_HEIGHT_FRAC = 0.6
INVENTORY_PANEL_GAP = 12
# Окно прайс-чека модов поднимается на 25% высоты экрана выше курсора.
MOD_MENU_VERTICAL_SHIFT_FRAC = 0.25


def compute_inventory_left(screen: tuple[int, int, int, int]) -> int:
    sx, _sy, sw, sh = screen
    return int(round(sx + sw - sh * INVENTORY_PANEL_HEIGHT_FRAC))


def compute_cursor_position_outside_inventory(
    cursor: tuple[int, int],
    size: tuple[int, int],
    screen: tuple[int, int, int, int],
    offset: tuple[int, int] = (18, 20),
) -> tuple[int, int]:
    """Позиция окна слева от курсора, не поверх правой панели инвентаря,
    и на 25% высоты экрана выше курсора."""
    cx, cy = cursor
    w, h = size
    sx, sy, sw, sh = screen
    ox, oy = offset
    x = cx - w - ox
    if x < sx + ox:
        x = cx + ox
    inventory_left = compute_inventory_left(screen)
    if cx >= inventory_left:
        x = min(x, inventory_left - w - INVENTORY_PANEL_GAP)
    x = max(sx, min(x, sx + sw - w))
    y = cy + oy - int(round(sh * MOD_MENU_VERTICAL_SHIFT_FRAC))
    y = max(sy, min(y, sy + sh - h))
    return int(x), int(y)


def compute_position(
    anchor: tuple[int, int, int, int],
    size: tuple[int, int],
    screen: tuple[int, int, int, int],
    offset: tuple[int, int] = (8, 0),
) -> tuple[int, int]:
    ax, ay, aw, _ah = anchor
    w, h = size
    sx, sy, sw, sh = screen
    ox, _oy = offset
    x = ax + aw + ox
    if x + w > sx + sw:
        x = ax - ox - w
    if x < sx:
        x = sx
    y = max(sy, min(ay, sy + sh - h))
    return int(x), int(y)


def format_title(name_en: str | None, name_ru: str | None, language: str | None = None) -> str:
    en = (name_en or "").strip()
    ru = (name_ru or "").strip()
    lang = str(language or "").strip().lower()
    if lang == "en":
        return en or ru
    if lang == "ru":
        return ru or en
    if en and ru and en != ru:
        return f"{en}\n{ru}"
    return ru or en


def format_label(item_title: str, price_text: str) -> str:
    return f"{item_title}\n{price_text}"


def split_label(label: str) -> tuple[str, str]:
    if "\n" not in label:
        return label, ""
    title, _sep, price = label.rpartition("\n")
    return title, price


def _monitor_rect(ax: int, ay: int) -> tuple[int, int, int, int]:
    import win32api

    left, top, right, bottom = win32api.GetMonitorInfo(win32api.MonitorFromPoint((ax, ay), 2))["Monitor"]
    return int(left), int(top), int(right - left), int(bottom - top)


def _dpi_scale_at(x: int, y: int) -> float:
    try:
        user32 = ctypes.windll.user32
        user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
        user32.MonitorFromPoint.restype = wintypes.HANDLE
        monitor = user32.MonitorFromPoint(wintypes.POINT(int(x), int(y)), 2)
        if monitor:
            shcore = ctypes.windll.shcore
            shcore.GetDpiForMonitor.argtypes = [
                wintypes.HANDLE,
                ctypes.c_int,
                ctypes.POINTER(wintypes.UINT),
                ctypes.POINTER(wintypes.UINT),
            ]
            shcore.GetDpiForMonitor.restype = wintypes.HRESULT
            dpi_x = wintypes.UINT()
            dpi_y = wintypes.UINT()
            if shcore.GetDpiForMonitor(monitor, 0, ctypes.byref(dpi_x), ctypes.byref(dpi_y)) == 0 and dpi_x.value:
                return float(dpi_x.value) / 96.0
    except Exception:
        pass
    try:
        dpi = ctypes.windll.user32.GetDpiForSystem()
        if dpi:
            return float(dpi) / 96.0
    except Exception:
        pass
    return 1.0


def _premultiply(image: Image.Image) -> bytes:
    r, g, b, a = image.convert("RGBA").split()
    r = ImageChops.multiply(r, a)
    g = ImageChops.multiply(g, a)
    b = ImageChops.multiply(b, a)
    return Image.merge("RGBA", (b, g, r, a)).tobytes()


WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
        ("hIconSm", wintypes.HICON),
    ]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [
        ("BlendOp", ctypes.c_ubyte),
        ("BlendFlags", ctypes.c_ubyte),
        ("SourceConstantAlpha", ctypes.c_ubyte),
        ("AlphaFormat", ctypes.c_ubyte),
    ]


WS_POPUP = 0x80000000
WS_EX_TOPMOST = 0x00000008
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_LAYERED = 0x00080000
WS_EX_NOACTIVATE = 0x08000000
SW_HIDE = 0
SW_SHOWNOACTIVATE = 4
HWND_TOPMOST = -1
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
ULW_ALPHA = 0x00000002
AC_SRC_OVER = 0
AC_SRC_ALPHA = 1
DIB_RGB_COLORS = 0
BI_RGB = 0
BADGE_CLASS_NAME = "PriceLensBadge"


def _bind_win32():
    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32
    kernel32 = ctypes.windll.kernel32
    user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.DefWindowProcW.restype = ctypes.c_ssize_t
    user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
    user32.RegisterClassExW.restype = wintypes.ATOM
    user32.CreateWindowExW.argtypes = [
        wintypes.DWORD,
        wintypes.LPCWSTR,
        wintypes.LPCWSTR,
        wintypes.DWORD,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.HWND,
        wintypes.HMENU,
        wintypes.HINSTANCE,
        wintypes.LPVOID,
    ]
    user32.CreateWindowExW.restype = wintypes.HWND
    user32.UpdateLayeredWindow.argtypes = [
        wintypes.HWND,
        wintypes.HDC,
        ctypes.POINTER(wintypes.POINT),
        ctypes.POINTER(wintypes.SIZE),
        wintypes.HDC,
        ctypes.POINTER(wintypes.POINT),
        wintypes.DWORD,
        ctypes.POINTER(BLENDFUNCTION),
        wintypes.DWORD,
    ]
    user32.UpdateLayeredWindow.restype = wintypes.BOOL
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.ShowWindow.restype = wintypes.BOOL
    user32.SetWindowPos.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.UINT,
    ]
    user32.SetWindowPos.restype = wintypes.BOOL
    gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
    gdi32.CreateCompatibleDC.restype = wintypes.HDC
    gdi32.CreateDIBSection.argtypes = [
        wintypes.HDC,
        ctypes.POINTER(BITMAPINFO),
        wintypes.UINT,
        ctypes.POINTER(ctypes.c_void_p),
        wintypes.HANDLE,
        wintypes.DWORD,
    ]
    gdi32.CreateDIBSection.restype = wintypes.HBITMAP
    gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
    gdi32.SelectObject.restype = wintypes.HGDIOBJ
    gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    gdi32.DeleteObject.restype = wintypes.BOOL
    gdi32.DeleteDC.argtypes = [wintypes.HDC]
    gdi32.DeleteDC.restype = wintypes.BOOL
    user32.GetDC.argtypes = [wintypes.HWND]
    user32.GetDC.restype = wintypes.HDC
    user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    user32.ReleaseDC.restype = ctypes.c_int
    kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
    kernel32.GetModuleHandleW.restype = wintypes.HMODULE
    return user32, gdi32, kernel32


class PriceOverlay:
    def __init__(self, offset: tuple[int, int] = (0, 0)) -> None:
        import tkinter as tk

        self.offset = offset
        self._visible = False
        self._last: tuple | None = None
        self.scale = SCALE
        self.x = 0
        self.y = 0
        self.width = 0
        self.height = 0
        self.root = tk.Tk()
        self.root.withdraw()
        self.user32, self.gdi32, self.kernel32 = _bind_win32()
        self._wndproc = WNDPROC(self._proc)
        hinstance = self.kernel32.GetModuleHandleW(None)
        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.lpfnWndProc = self._wndproc
        wc.hInstance = hinstance
        wc.lpszClassName = BADGE_CLASS_NAME
        self.user32.RegisterClassExW(ctypes.byref(wc))
        ex_style = WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST
        self.hwnd = self.user32.CreateWindowExW(
            ex_style,
            BADGE_CLASS_NAME,
            "",
            WS_POPUP,
            0,
            0,
            1,
            1,
            None,
            None,
            hinstance,
            None,
        )
        if not self.hwnd:
            raise ctypes.WinError(ctypes.windll.kernel32.GetLastError())

    def _proc(self, hwnd, message, wparam, lparam):
        return self.user32.DefWindowProcW(hwnd, message, wparam, lparam)

    def _present(self, bgra: bytes, width: int, height: int, x: int, y: int) -> None:
        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = width
        bmi.bmiHeader.biHeight = -height
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = BI_RGB
        bits = ctypes.c_void_p()
        hdc_screen = self.user32.GetDC(None)
        hdc_mem = self.gdi32.CreateCompatibleDC(hdc_screen)
        hbitmap = self.gdi32.CreateDIBSection(hdc_mem, ctypes.byref(bmi), DIB_RGB_COLORS, ctypes.byref(bits), None, 0)
        if not hbitmap or not bits.value:
            error = self.kernel32.GetLastError()
            self.gdi32.DeleteDC(hdc_mem)
            self.user32.ReleaseDC(None, hdc_screen)
            raise ctypes.WinError(error)
        ctypes.memmove(bits.value, bgra, len(bgra))
        old_bitmap = self.gdi32.SelectObject(hdc_mem, hbitmap)
        point_dst = wintypes.POINT(x, y)
        size = wintypes.SIZE(width, height)
        point_src = wintypes.POINT(0, 0)
        blend = BLENDFUNCTION(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)
        ok = self.user32.UpdateLayeredWindow(
            self.hwnd,
            hdc_screen,
            ctypes.byref(point_dst),
            ctypes.byref(size),
            hdc_mem,
            ctypes.byref(point_src),
            0,
            ctypes.byref(blend),
            ULW_ALPHA,
        )
        error = 0 if ok else self.kernel32.GetLastError()
        self.gdi32.SelectObject(hdc_mem, old_bitmap)
        self.gdi32.DeleteObject(hbitmap)
        self.gdi32.DeleteDC(hdc_mem)
        self.user32.ReleaseDC(None, hdc_screen)
        if not ok:
            raise ctypes.WinError(error)
        self.width = width
        self.height = height
        self.x = x
        self.y = y

    def show(
        self,
        label: str,
        anchor: tuple[int, int, int, int] | None = None,
        cursor=None,
        detail: str = "",
        links=None,
        icon=None,
        version: str = "",
        update_available: bool = False,
    ) -> None:
        if icon is None or isinstance(icon, Image.Image):
            icon_key = id(icon) if icon is not None else None
        else:
            icon_key = str(icon)
        key = (
            label,
            anchor,
            cursor,
            detail,
            tuple(links or ()),
            icon_key,
            version,
            bool(update_available),
        )
        if self._visible and self._last == key:
            return
        point = cursor if cursor is not None else anchor
        if point is not None:
            self.scale = _dpi_scale_at(point[0], point[1])
        title, price = split_label(label)
        image = render_panel(
            title,
            price,
            detail,
            links,
            self.scale,
            icon=icon,
            version=version,
            update_available=update_available,
        )
        size = (image.width, image.height)
        if cursor is not None:
            screen = _monitor_rect(cursor[0], cursor[1])
            x, y = compute_cursor_position(cursor, size, screen, self.offset)
        elif anchor is not None:
            screen = _monitor_rect(anchor[0], anchor[1])
            x, y = compute_position(anchor, size, screen, self.offset)
        else:
            x, y = 0, 0
        self._present(_premultiply(image), image.width, image.height, x, y)
        if not self._visible:
            self.user32.ShowWindow(self.hwnd, SW_SHOWNOACTIVATE)
        self.user32.SetWindowPos(self.hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
        self._visible = True
        self._last = key

    def hide(self) -> None:
        if self._visible:
            self.user32.ShowWindow(self.hwnd, SW_HIDE)
        self._visible = False
        self._last = None

    def run(self) -> None:
        self.root.mainloop()

    def stop(self) -> None:
        try:
            self.root.quit()
        except Exception:
            pass
