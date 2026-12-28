from __future__ import annotations

import base64
import io
import time

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from pricelens.changelog import format_version_heading, load_changelog
from pricelens.hotkey import (
    display_hotkey,
    is_modifier_keysym,
    modifiers_pressed,
    mouse_button_down,
    spec_from_key,
    spec_from_mouse_button,
)
from pricelens.overlay import (
    DETAIL_FONTS,
    DETAIL_FG,
    DIVIDER_FG,
    NAME_FONTS,
    NAME_FG,
    PANEL_BORDER,
    PANEL_FILL_BOTTOM,
    PANEL_FILL_TOP,
    PRICE_FONTS,
)

PANEL_W = 600
PANEL_H = 544
BG_KEY = "#010203"

TABS = (
    ("scan", "Сканирование"),
    ("prices", "Цены"),
    ("updates", "Обновления"),
    ("about", "О программе"),
)

C_TEXT = "#f7e8c5"
C_NAME = "#d6b470"
C_GOLD_TEXT = "#d6b470"
C_BODY = "#c7b79b"
C_MUTED = "#8d8374"
C_GOLD = "#ab8650"
C_GOLD_BRIGHT = "#e8c684"
C_CARD = "#0a1015"
C_CARD_SEL = "#1b170f"
C_CARD_LINE = "#3d3220"
C_SEP = "#2a2214"
C_ERR = "#c98c6a"
C_DARK = "#080d12"

GITHUB_URL = "https://github.com/dzaruman/PriceLens"
FALLBACK_LEAGUES = ("Standard", "Hardcore", "Early Access")
GAME_LANGUAGE_OPTIONS = (("ru", "Русский"), ("en", "English"))
REFRESH_INTERVAL_OPTIONS = (
    (0, "вручную", 72),
    (5, "5 мин", 54),
    (10, "10 мин", 58),
    (15, "15 мин", 58),
    (30, "30 мин", 58),
)
LEAGUE_ROW_H = 26
LEAGUE_SCROLL_ROW_H = 20
LEAGUE_MAX_ROWS = 8
LEAGUE_MAX_VISIBLE = 7


def league_options(state: dict) -> list[tuple[str, str]]:
    options: list[tuple[str, str]] = []
    seen: set[str] = set()

    def add(league_id, label=None) -> None:
        league_id = str(league_id or "").strip()
        if not league_id or league_id in seen:
            return
        seen.add(league_id)
        name = str(label or "").strip() or league_id
        options.append((league_id, name))

    raw = state.get("leagues") if isinstance(state, dict) else None
    if isinstance(raw, list):
        for entry in raw:
            if isinstance(entry, dict):
                add(entry.get("id"), entry.get("name"))
    add((state or {}).get("league"))
    for name in FALLBACK_LEAGUES:
        add(name)
    return options


def _plural(n: int, one: str, few: str, many: str) -> str:
    n = abs(int(n))
    if n % 10 == 1 and n % 100 != 11:
        return one
    if 2 <= n % 10 <= 4 and not (12 <= n % 100 <= 14):
        return few
    return many


def interval_text(minutes) -> str:
    try:
        value = int(round(float(minutes or 0)))
    except (TypeError, ValueError):
        value = 0
    if value <= 0:
        return "вручную"
    if value == 1:
        return "каждую минуту"
    if value % 10 == 1 and value % 100 != 11:
        return f"каждую {value} минуту"
    return f"каждые {value} {_plural(value, 'минуту', 'минуты', 'минут')}"


def format_fetched_at(fetched_at) -> str:
    try:
        timestamp = float(fetched_at or 0)
    except (TypeError, ValueError):
        return "—"
    if timestamp <= 0:
        return "ещё не обновлялось"
    try:
        now = time.localtime()
        moment = time.localtime(timestamp)
        if (moment.tm_year, moment.tm_yday) == (now.tm_year, now.tm_yday):
            return "сегодня, " + time.strftime("%H:%M", moment)
        return time.strftime("%d.%m, %H:%M", moment)
    except (OSError, OverflowError, ValueError):
        return "—"


def update_button_action(state: dict) -> tuple[str, str]:
    status = str(state.get("update_status") or "").strip()
    latest = str(state.get("latest_version") or "").strip()
    if not state.get("updates_enabled", True):
        return "Проверка обновлений выключена", "disabled"
    if state.get("update_busy"):
        return "Обновление…", "busy"
    if state.get("update_available") and latest:
        return f"Обновить до v{latest} и перезапустить", "apply"
    if status == "Проверяю обновления…":
        return "Проверяю…", "busy"
    return "Проверить обновления", "check"


def _load_font(candidates, size):
    for path in candidates:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def _lerp_color(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(4))


def _vertical_gradient(size, stops):
    w, h = size
    image = Image.new("RGBA", size)
    draw = ImageDraw.Draw(image)
    for y in range(h):
        t = y / max(1, h - 1)
        color = stops[-1][1]
        for (pos_a, col_a), (pos_b, col_b) in zip(stops, stops[1:]):
            if pos_a <= t <= pos_b:
                local = 0.0 if pos_b == pos_a else (t - pos_a) / (pos_b - pos_a)
                color = _lerp_color(col_a, col_b, local)
                break
        draw.line([(0, y), (w, y)], fill=color)
    return image


def _chamfer_points(x0, y0, x1, y1, cut):
    return [
        (x0 + cut, y0),
        (x1 - cut, y0),
        (x1, y0 + cut),
        (x1, y1 - cut),
        (x1 - cut, y1),
        (x0 + cut, y1),
        (x0, y1 - cut),
        (x0, y0 + cut),
    ]


def _diamond_points(cx, cy, radius):
    return [(cx, cy - radius), (cx + radius, cy), (cx, cy + radius), (cx - radius, cy)]


def render_background(version: str = "", scale: float = 1.0, logo_path=None) -> Image.Image:
    scale = max(0.5, float(scale or 1.0))
    u = 2.0 * scale
    w, h = PANEL_W, PANEL_H

    def P(value: float) -> int:
        return int(round(value * u))

    img = Image.new("RGBA", (P(w), P(h)), (0, 0, 0, 0))
    outer = _chamfer_points(0, 0, w, h, 10)
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).polygon([(P(x), P(y)) for x, y in outer], fill=255)
    gradient = _vertical_gradient(
        img.size,
        (
            (0.0, PANEL_FILL_TOP),
            (0.55, (13, 20, 26, 255)),
            (1.0, PANEL_FILL_BOTTOM),
        ),
    )
    img.paste(gradient, (0, 0), mask)

    sheen = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(sheen).ellipse(
        [P(-90), P(-210), P(w + 90), P(118)],
        fill=(94, 122, 140, 44),
    )
    sheen = sheen.filter(ImageFilter.GaussianBlur(P(38)))
    sheen.putalpha(ImageChops.multiply(sheen.getchannel("A"), mask))
    img.alpha_composite(sheen)

    draw = ImageDraw.Draw(img, "RGBA")
    draw.line(
        [(P(x), P(y)) for x, y in outer + [outer[0]]],
        fill=PANEL_BORDER,
        width=max(1, P(1.7)),
        joint="curve",
    )
    inset = 4
    inner = _chamfer_points(inset, inset, w - inset, h - inset, 7)
    draw.line(
        [(P(x), P(y)) for x, y in inner + [inner[0]]],
        fill=(84, 68, 42, 255),
        width=max(1, P(1.0)),
    )
    c = 9
    accent_w = max(2, P(1.8))
    for x0, y0, x1, y1 in (
        (c + 1, 1, 1, c + 1),
        (w - c - 1, 1, w - 1, c + 1),
        (c + 1, h - 1, 1, h - c - 1),
        (w - c - 1, h - 1, w - 1, h - c - 1),
    ):
        draw.line([(P(x0), P(y0)), (P(x1), P(y1))], fill=(232, 198, 132, 255), width=accent_w)

    cx, cy, r = 36, 37, 19
    logo = None
    if logo_path:
        try:
            with Image.open(logo_path) as source:
                logo = source.convert("RGBA")
        except Exception:
            logo = None
    if logo is not None:
        size = max(1, P(2 * r))
        logo = logo.resize((size, size), Image.LANCZOS)
        mask = Image.new("L", (size, size), 0)
        ImageDraw.Draw(mask).polygon(
            [(P(x), P(y)) for x, y in _chamfer_points(0, 0, 2 * r, 2 * r, 5)],
            fill=255,
        )
        img.paste(logo, (P(cx - r), P(cy - r)), mask)
    else:
        draw.ellipse(
            [P(cx - r), P(cy - r), P(cx + r), P(cy + r)],
            fill=(12, 17, 22, 255),
            outline=(133, 105, 58, 255),
            width=max(1, P(1.3)),
        )
        inner_r = r - 3
        draw.ellipse(
            [P(cx - inner_r), P(cy - inner_r), P(cx + inner_r), P(cy + inner_r)],
            outline=(70, 56, 33, 255),
            width=max(1, P(1.0)),
        )
        draw.polygon([(P(x), P(y)) for x, y in _diamond_points(cx, cy, 6)], fill=(170, 138, 86, 255))

    title_font = _load_font(PRICE_FONTS, P(17.5))
    sub_font = _load_font(DETAIL_FONTS, P(10.5))
    ver_font = _load_font(DETAIL_FONTS, P(10))
    hint_font = _load_font(DETAIL_FONTS, P(10))

    draw.text((P(300), P(33)), "НАСТРОЙКИ", font=title_font, fill=NAME_FG, anchor="mm")
    draw.text((P(300), P(52)), "Сканирование и цены", font=sub_font, fill=DETAIL_FG, anchor="mm")
    if version:
        draw.text((P(548), P(37)), f"PriceLens v{version}", font=ver_font, fill=DETAIL_FG, anchor="rm")

    def divider(y):
        draw.line([(P(17), P(y)), (P(283), P(y))], fill=(105, 85, 52, 255), width=max(1, P(1.0)))
        draw.line([(P(317), P(y)), (P(583), P(y))], fill=(105, 85, 52, 255), width=max(1, P(1.0)))
        draw.polygon([(P(x), P(yv)) for x, yv in _diamond_points(300, y, 3.6)], fill=(206, 166, 96, 255))
        for dx in (-12, 12):
            draw.polygon([(P(x), P(yv)) for x, yv in _diamond_points(300 + dx, y, 1.5)], fill=(150, 124, 76, 255))

    divider(78)
    divider(PANEL_H - 58)

    draw.line([(P(159), P(92)), (P(159), P(PANEL_H - 72))], fill=(50, 42, 27, 255), width=max(1, P(1.0)))

    out_size = (max(1, int(round(w * scale))), max(1, int(round(h * scale))))
    if img.size != out_size:
        img = img.resize(out_size, Image.LANCZOS)
    return img


class SettingsWindow:
    def __init__(
        self,
        parent,
        get_state,
        on_hotkey_change=None,
        on_mod_hotkey_change=None,
        on_kalguuran_hotkey_change=None,
        on_game_language_change=None,
        on_league_change=None,
        on_refresh_prices=None,
        on_refresh_interval_change=None,
        on_check_updates=None,
        on_apply_update=None,
        on_toggle_updates=None,
        on_open_url=None,
        on_close=None,
        version: str = "",
        changelog_path=None,
        logo_path=None,
    ) -> None:
        import tkinter as tk

        self._tk = tk
        self._parent = parent
        self._get_state = get_state
        self._on_hotkey_change = on_hotkey_change
        self._on_mod_hotkey_change = on_mod_hotkey_change
        self._on_kalguuran_hotkey_change = on_kalguuran_hotkey_change
        self._on_game_language_change = on_game_language_change
        self._on_league_change = on_league_change
        self._on_refresh_prices = on_refresh_prices
        self._on_refresh_interval_change = on_refresh_interval_change
        self._on_check_updates = on_check_updates
        self._on_apply_update = on_apply_update
        self._on_toggle_updates = on_toggle_updates
        self._on_open_url = on_open_url
        self._on_close = on_close
        self._version = version
        self._changelog_path = changelog_path
        self._logo_path = logo_path
        self._changelog_entries = None
        self._changes_frame = None
        self._changes_text = None

        self._scale = self._detect_scale(parent)
        cw = max(1, int(round(PANEL_W * self._scale)))
        ch = max(1, int(round(PANEL_H * self._scale)))
        self._cw = cw
        self._ch = ch

        self._tab = "scan"
        self._recording = False
        self._recording_target = None
        self._message_target = "scan"
        self._mouse_armed = False
        self._mouse_job = None
        self._message = ""
        self._league_open = False
        self._league_scroll = 0
        self._regions: list[tuple[float, float, float, float, object]] = []
        self._drag = None
        self._hover_regions = None
        self._poll_job = None
        self._last_sig = None
        self._closed = False
        self._bg_photo = None

        self.window = tk.Toplevel(parent)
        self.window.withdraw()
        self.window.overrideredirect(True)
        self.window.configure(bg=BG_KEY)
        try:
            self.window.attributes("-topmost", True)
        except Exception:
            pass
        try:
            self.window.attributes("-transparentcolor", BG_KEY)
        except Exception:
            pass
        self.canvas = tk.Canvas(
            self.window,
            width=cw,
            height=ch,
            bg=BG_KEY,
            highlightthickness=0,
            bd=0,
        )
        self.canvas.pack()
        self._draw_background()
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<Motion>", self._on_motion)
        self.window.bind("<KeyPress>", self._on_key)
        self.window.bind("<MouseWheel>", self._on_wheel)
        self.window.protocol("WM_DELETE_WINDOW", self.close)

        self._render()
        self._place()
        self.window.deiconify()
        self.window.lift()
        self.window.focus_force()
        try:
            self.window.grab_set()
        except Exception:
            pass
        self._schedule_poll()

    @staticmethod
    def _detect_scale(parent) -> float:
        try:
            value = float(parent.winfo_fpixels("1i")) / 96.0
            if 0.75 <= value <= 4.0:
                return value
        except Exception:
            pass
        return 1.0

    def _place(self) -> None:
        try:
            from pricelens.screen import cursor_pos, monitor_rect_for_point

            cursor = cursor_pos()
            mon_left, mon_top, mon_w, mon_h = monitor_rect_for_point(cursor[0], cursor[1])
            x = mon_left + max(0, (mon_w - self._cw) // 2)
            y = mon_top + max(0, (mon_h - self._ch) // 2)
        except Exception:
            try:
                x = max(0, (self.window.winfo_screenwidth() - self._cw) // 2)
                y = max(0, (self.window.winfo_screenheight() - self._ch) // 2)
            except Exception:
                x = y = 100
        self.window.geometry(f"{self._cw}x{self._ch}+{x}+{y}")

    def _draw_background(self) -> None:
        image = render_background(self._version, self._scale, self._logo_path)
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        data = base64.b64encode(buffer.getvalue()).decode("ascii")
        self._bg_photo = self._tk.PhotoImage(data=data)
        self.canvas.create_image(0, 0, image=self._bg_photo, anchor="nw")

    def _p(self, value: float) -> int:
        return int(round(value * self._scale))

    def _font(self, family: str, size: float, weight: str = "normal"):
        return (family, -max(1, self._p(size)), weight)

    def _text(self, x, y, text, family, size, fill, anchor="nw", weight="normal", width=None):
        options = {
            "text": text,
            "font": self._font(family, size, weight),
            "fill": fill,
            "anchor": anchor,
            "tags": ("ui",),
        }
        if width:
            options["width"] = self._p(width)
        return self.canvas.create_text(self._p(x), self._p(y), **options)

    def _poly(self, x0, y0, x1, y1, cut, fill="", outline="", width=1.0):
        points = _chamfer_points(x0, y0, x1, y1, cut)
        flat = []
        for px, py in points:
            flat.extend((self._p(px), self._p(py)))
        return self.canvas.create_polygon(
            *flat,
            fill=fill,
            outline=outline,
            width=max(1, self._p(width)) if outline else 0,
            tags=("ui",),
        )

    def _diamond(self, cx, cy, radius, fill="", outline="", width=1.0):
        points = _diamond_points(cx, cy, radius)
        flat = []
        for px, py in points:
            flat.extend((self._p(px), self._p(py)))
        return self.canvas.create_polygon(
            *flat,
            fill=fill,
            outline=outline,
            width=max(1, self._p(width)) if outline else 0,
            tags=("ui",),
        )

    def _line(self, x0, y0, x1, y1, fill, width=1.0):
        return self.canvas.create_line(
            self._p(x0),
            self._p(y0),
            self._p(x1),
            self._p(y1),
            fill=fill,
            width=max(1, self._p(width)),
            tags=("ui",),
        )

    def _region(self, x0, y0, x1, y1, callback) -> None:
        self._regions.append((x0, y0, x1, y1, callback))

    def _button(self, x0, y0, x1, y1, text, callback, primary=False):
        if primary:
            self._poly(x0, y0, x1, y1, 4, fill="#b8925a", outline=C_GOLD_BRIGHT, width=1.2)
            color = "#16110a"
        else:
            self._poly(x0, y0, x1, y1, 4, fill=C_DARK, outline=C_GOLD, width=1.2)
            color = C_TEXT
        self._text(
            (x0 + x1) / 2.0,
            (y0 + y1) / 2.0,
            text,
            "Segoe UI",
            11.5,
            color,
            anchor="center",
            weight="bold" if primary else "normal",
        )
        self._region(x0, y0, x1, y1, callback)

    def _state(self) -> dict:
        try:
            state = self._get_state()
            return state if isinstance(state, dict) else {}
        except Exception:
            return {}

    def _safe_render(self) -> None:
        if self._closed:
            return
        try:
            if not self.window.winfo_exists():
                return
        except Exception:
            return
        self._render()

    def _destroy_changes(self) -> None:
        self._changes_text = None
        frame = self._changes_frame
        self._changes_frame = None
        if frame is not None:
            try:
                frame.destroy()
            except Exception:
                pass

    def _on_wheel(self, event) -> str:
        try:
            delta = int(getattr(event, "delta", 0))
        except Exception:
            delta = 0
        if self._league_open and delta:
            self._scroll_leagues(-1 if delta > 0 else 1)
            return "break"
        text = self._changes_text
        if text is None:
            return "break"
        try:
            if delta:
                text.yview_scroll(-3 if delta > 0 else 3, "units")
        except Exception:
            pass
        return "break"

    def _render(self) -> None:
        self._destroy_changes()
        self.canvas.delete("ui")
        self._regions = []
        state = self._state()
        self._draw_sidebar()
        if self._tab == "prices":
            self._draw_prices(state)
        elif self._tab == "updates":
            self._draw_updates(state)
        elif self._tab == "about":
            self._draw_about(state)
        else:
            self._draw_scan(state)
        self._draw_close_button()
        self._last_sig = self._signature(state)

    def _draw_close_button(self) -> None:
        cx, cy, r = 573, 37, 5.5
        self._line(cx - r, cy - r, cx + r, cy + r, C_GOLD_TEXT, 1.6)
        self._line(cx - r, cy + r, cx + r, cy - r, C_GOLD_TEXT, 1.6)
        self._region(cx - 15, cy - 15, cx + 15, cy + 15, self.close)

    def _signature(self, state: dict):
        return (
            self._tab,
            self._recording,
            self._recording_target,
            self._message,
            self._message_target,
            self._league_open,
            self._league_scroll,
            tuple(league_options(state)),
            state.get("mode"),
            state.get("hotkey"),
            state.get("mod_hotkey"),
            state.get("kalguuran_hotkey"),
            state.get("league"),
            state.get("game_language"),
            state.get("fetched_at"),
            state.get("refresh_minutes"),
            state.get("updates_enabled"),
            state.get("update_available"),
            state.get("latest_version"),
            state.get("update_status"),
            state.get("update_busy"),
            state.get("prices_busy"),
            state.get("prices_message"),
            state.get("prices_seq"),
        )

    def _draw_sidebar(self) -> None:
        for index, (key, title) in enumerate(TABS):
            y0 = 92 + index * 40
            y1 = y0 + 34
            active = key == self._tab
            if active:
                self._poly(17, y0, 149, y1, 4, fill="#211b10", outline="#6b5735", width=1.0)
            self._diamond(
                31,
                (y0 + y1) / 2.0,
                3.4,
                fill=C_GOLD_BRIGHT if active else "#5f4e32",
            )
            self._text(
                42,
                (y0 + y1) / 2.0,
                title,
                "Segoe UI",
                12.5,
                C_TEXT if active else C_MUTED,
                anchor="w",
                weight="bold" if active else "normal",
            )
            self._region(17, y0, 151, y1 + 4, lambda k=key: self._select_tab(k))

    def _select_tab(self, key: str) -> None:
        if self._recording:
            self._cancel_recording()
        self._league_open = False
        self._tab = key
        self._message = ""
        self._safe_render()

    def _draw_scan(self, state: dict) -> None:
        x0, x1 = 175, 583
        hotkey = display_hotkey(state.get("hotkey") or "Ctrl+F")

        self._text(x0, 92, "КЛАВИША ИЛИ КНОПКА МЫШИ", "Segoe UI", 9.5, C_GOLD, weight="bold")
        self._line(x0 + 176, 99, x1, 99, C_SEP)

        self._text(x0, 114, "Сканировать под курсором", "Segoe UI", 12.5, C_BODY)
        recording_scan = self._recording and self._recording_target == "scan"
        if self._message and self._message_target == "scan":
            hint_text, hint_color = self._message, C_ERR
        elif recording_scan:
            hint_text, hint_color = "Нажмите клавишу/кнопку · Esc — отмена", C_GOLD_BRIGHT
        else:
            hint_text, hint_color = "Запуск выбранной клавишей/кнопкой", C_MUTED
        self._text(x0, 134, hint_text, "Segoe UI", 10, hint_color)

        if recording_scan:
            kx0, kx1 = x1 - 190, x1
            key_label = "Нажмите кнопку…"
            key_family, key_size, key_weight, key_color = "Segoe UI", 10.5, "bold", C_GOLD_BRIGHT
        else:
            key_w = max(132, 30 + len(hotkey) * 9)
            kx0, kx1 = x1 - key_w, x1
            key_label = hotkey
            key_family, key_size, key_weight, key_color = "Palatino Linotype", 12.5, "bold", C_TEXT
        ky0, ky1 = 110, 144
        self._poly(
            kx0,
            ky0,
            kx1,
            ky1,
            4,
            fill=C_DARK,
            outline=C_GOLD_BRIGHT if recording_scan else C_GOLD,
            width=1.5,
        )
        self._text(
            (kx0 + kx1) / 2.0,
            (ky0 + ky1) / 2.0,
            key_label,
            key_family,
            key_size,
            key_color,
            anchor="center",
            weight=key_weight,
        )
        self._region(kx0, ky0, kx1, ky1, lambda: self._toggle_recording("scan"))

        self._line(x0, 156, x1, 156, C_SEP)

        self._text(x0, 166, "Обновлять цены", "Segoe UI", 12.5, C_BODY)
        league = state.get("league") or "—"
        self._text(x0, 186, f"poe.ninja, лига {league}", "Segoe UI", 10, C_MUTED, width=255)
        pill_w = 132
        px0 = x1 - pill_w
        self._poly(px0, 170, x1, 198, 3, fill=C_DARK, outline=C_CARD_LINE, width=1.0)
        self._text(
            (px0 + x1) / 2.0,
            184,
            interval_text(state.get("refresh_minutes", 10)),
            "Segoe UI",
            10.5,
            C_BODY,
            anchor="center",
        )

        self._line(x0, 210, x1, 210, C_SEP)

        self._text(x0, 220, "Язык игры", "Segoe UI", 12.5, C_BODY)
        self._text(
            x0,
            240,
            "Язык названий предметов в клиенте",
            "Segoe UI",
            10,
            C_MUTED,
            width=215,
        )
        language = state.get("game_language") or "ru"
        pill_w = 58
        gap = 4
        options = GAME_LANGUAGE_OPTIONS
        lx0 = x1 - (pill_w * len(options) + gap * (len(options) - 1))
        for index, (code, label) in enumerate(options):
            bx0 = lx0 + index * (pill_w + gap)
            bx1 = bx0 + pill_w
            active = code == language
            self._poly(
                bx0,
                224,
                bx1,
                252,
                3,
                fill="#1c170d" if active else C_DARK,
                outline=C_GOLD_BRIGHT if active else C_CARD_LINE,
                width=1.2 if active else 1.0,
            )
            self._text(
                (bx0 + bx1) / 2.0,
                238,
                label,
                "Segoe UI",
                10.5,
                C_GOLD_BRIGHT if active else C_BODY,
                anchor="center",
                weight="bold" if active else "normal",
            )
            self._region(bx0, 224, bx1, 252, lambda c=code: self._set_game_language(c))

        self._line(x0, 266, x1, 266, C_SEP)
        self._text(x0, 276, "Прайс-чек модов", "Segoe UI", 12.5, C_BODY)
        recording_mod = self._recording and self._recording_target == "mod"
        if self._message and self._message_target == "mod":
            mod_hint, mod_hint_color = self._message, C_ERR
        elif recording_mod:
            mod_hint, mod_hint_color = "Нажмите клавишу/кнопку · Esc — отмена", C_GOLD_BRIGHT
        else:
            mod_hint, mod_hint_color = "Открывает выбор модов и ищет цену по trade2", C_MUTED
        self._text(x0, 296, mod_hint, "Segoe UI", 10, mod_hint_color, width=225)
        mod_hotkey = display_hotkey(state.get("mod_hotkey") or "Ctrl+Alt+F")
        if recording_mod:
            mx0, mx1 = x1 - 190, x1
            mod_label = "Нажмите кнопку…"
            mod_family, mod_size, mod_weight, mod_color = "Segoe UI", 10.5, "bold", C_GOLD_BRIGHT
        else:
            mod_w = max(170, 30 + len(mod_hotkey) * 9)
            mx0, mx1 = x1 - mod_w, x1
            mod_label = mod_hotkey
            mod_family, mod_size, mod_weight, mod_color = "Palatino Linotype", 12.5, "bold", C_TEXT
        my0, my1 = 272, 306
        self._poly(
            mx0,
            my0,
            mx1,
            my1,
            4,
            fill=C_DARK,
            outline=C_GOLD_BRIGHT if recording_mod else C_GOLD,
            width=1.5,
        )
        self._text(
            (mx0 + mx1) / 2.0,
            (my0 + my1) / 2.0,
            mod_label,
            mod_family,
            mod_size,
            mod_color,
            anchor="center",
            weight=mod_weight,
        )
        self._region(mx0, my0, mx1, my1, lambda: self._toggle_recording("mod"))

        self._line(x0, 320, x1, 320, C_SEP)
        self._text(x0, 332, "Калгуурские камни", "Segoe UI", 12.5, C_BODY)
        recording_kal = self._recording and self._recording_target == "kalguuran"
        if self._message and self._message_target == "kalguuran":
            kal_hint, kal_hint_color = self._message, C_ERR
        elif recording_kal:
            kal_hint, kal_hint_color = "Нажмите клавишу/кнопку · Esc — отмена", C_GOLD_BRIGHT
        else:
            kal_hint, kal_hint_color = "Открывает список камней и поиск по trade2", C_MUTED
        self._text(x0, 352, kal_hint, "Segoe UI", 10, kal_hint_color, width=225)
        kal_hotkey = display_hotkey(state.get("kalguuran_hotkey") or "")
        if recording_kal:
            kx0, kx1 = x1 - 190, x1
            kal_label = "Нажмите кнопку…"
            kal_family, kal_size, kal_weight, kal_color = "Segoe UI", 10.5, "bold", C_GOLD_BRIGHT
            kal_outline = C_GOLD_BRIGHT
        elif kal_hotkey:
            key_w = max(132, 30 + len(kal_hotkey) * 9)
            kx0, kx1 = x1 - key_w, x1
            kal_label = kal_hotkey
            kal_family, kal_size, kal_weight, kal_color = "Palatino Linotype", 12.5, "bold", C_TEXT
            kal_outline = C_GOLD
        else:
            kx0, kx1 = x1 - 132, x1
            kal_label = "Не назначена"
            kal_family, kal_size, kal_weight, kal_color = "Segoe UI", 10.5, "normal", C_MUTED
            kal_outline = C_CARD_LINE
        ky0, ky1 = 326, 360
        self._poly(
            kx0,
            ky0,
            kx1,
            ky1,
            4,
            fill=C_DARK,
            outline=kal_outline,
            width=1.5 if (recording_kal or kal_hotkey) else 1.0,
        )
        self._text(
            (kx0 + kx1) / 2.0,
            (ky0 + ky1) / 2.0,
            kal_label,
            kal_family,
            kal_size,
            kal_color,
            anchor="center",
            weight=kal_weight,
        )
        self._region(kx0, ky0, kx1, ky1, lambda: self._toggle_recording("kalguuran"))

        self._line(x0, 374, x1, 374, C_SEP)
        self._text(x0, 386, "Автообновление цен", "Segoe UI", 12.5, C_BODY)
        self._text(
            x0,
            406,
            "Как часто обновлять цены с poe.ninja",
            "Segoe UI",
            10,
            C_MUTED,
            width=225,
        )
        try:
            current_interval = int(round(float(state.get("refresh_minutes", 10) or 0)))
        except (TypeError, ValueError):
            current_interval = 10
        total_w = sum(width for _v, _l, width in REFRESH_INTERVAL_OPTIONS) + 4 * (
            len(REFRESH_INTERVAL_OPTIONS) - 1
        )
        ix0 = x1 - total_w
        for value, label, width in REFRESH_INTERVAL_OPTIONS:
            bx1 = ix0 + width
            active = value == current_interval
            self._poly(
                ix0,
                420,
                bx1,
                448,
                3,
                fill="#1c170d" if active else C_DARK,
                outline=C_GOLD_BRIGHT if active else C_CARD_LINE,
                width=1.2 if active else 1.0,
            )
            self._text(
                (ix0 + bx1) / 2.0,
                434,
                label,
                "Segoe UI",
                10,
                C_GOLD_BRIGHT if active else C_BODY,
                anchor="center",
                weight="bold" if active else "normal",
            )
            self._region(ix0, 420, bx1, 448, lambda v=value: self._set_refresh_interval(v))
            ix0 = bx1 + 4

    def _set_refresh_interval(self, minutes: int) -> None:
        if self._recording:
            self._cancel_recording()
        if self._on_refresh_interval_change is not None:
            try:
                self._on_refresh_interval_change(minutes)
            except Exception:
                pass
        self._safe_render()

    def _draw_toggle(self, x0, y0, on: bool, callback) -> None:
        w, h = 40, 19
        self._poly(
            x0,
            y0,
            x0 + w,
            y0 + h,
            3,
            fill="#1c170d" if on else C_DARK,
            outline=C_GOLD,
            width=1.0,
        )
        knob_x = x0 + w - 3 - 13 if on else x0 + 3
        self._poly(
            knob_x,
            y0 + 3,
            knob_x + 13,
            y0 + h - 3,
            1.5,
            fill=C_GOLD_BRIGHT if on else "#8f7a52",
        )
        self._region(x0 - 8, y0 - 8, x0 + w + 6, y0 + h + 8, callback)

    def _set_game_language(self, language: str) -> None:
        if self._recording:
            self._cancel_recording()
        self._message = ""
        if self._on_game_language_change is not None:
            try:
                self._on_game_language_change(language)
            except Exception:
                pass
        self._safe_render()

    def _toggle_updates(self) -> None:
        if self._recording:
            self._cancel_recording()
        state = self._state()
        enabled = bool(state.get("updates_enabled", True))
        if self._on_toggle_updates is not None:
            try:
                self._on_toggle_updates(not enabled)
            except Exception:
                pass
        self._safe_render()

    def _toggle_recording(self, target: str = "scan") -> None:
        if self._recording and self._recording_target == target:
            self._cancel_recording()
            self._safe_render()
            return
        if self._recording:
            self._cancel_recording()
        self._recording = True
        self._recording_target = target
        self._message_target = target
        self._mouse_armed = False
        self._message = ""
        self._safe_render()
        try:
            self.window.focus_force()
        except Exception:
            pass
        self._schedule_mouse_poll()

    def _cancel_recording(self) -> None:
        self._recording = False
        self._recording_target = None
        self._mouse_armed = False
        self._message = ""
        if self._mouse_job is not None:
            try:
                self.window.after_cancel(self._mouse_job)
            except Exception:
                pass
            self._mouse_job = None

    def _schedule_mouse_poll(self) -> None:
        if not self._recording or self._closed:
            return
        try:
            self._mouse_job = self.window.after(25, self._poll_mouse)
        except Exception:
            self._mouse_job = None

    def _poll_mouse(self) -> None:
        self._mouse_job = None
        if self._closed or not self._recording:
            return
        vk = mouse_button_down()
        if not self._mouse_armed:
            if vk is None:
                self._mouse_armed = True
            self._schedule_mouse_poll()
            return
        if vk is not None:
            spec = spec_from_mouse_button(vk)
            self._finish_recording(spec)
            return
        self._schedule_mouse_poll()

    def _finish_recording(self, spec: str | None) -> None:
        target = self._recording_target or "scan"
        self._recording = False
        self._recording_target = None
        self._mouse_armed = False
        self._message = ""
        if self._mouse_job is not None:
            try:
                self.window.after_cancel(self._mouse_job)
            except Exception:
                pass
            self._mouse_job = None
        callbacks = {
            "mod": self._on_mod_hotkey_change,
            "kalguuran": self._on_kalguuran_hotkey_change,
        }
        callback = callbacks.get(target, self._on_hotkey_change)
        if spec and callback is not None:
            try:
                result = callback(spec)
            except Exception:
                result = None
            if result is False:
                self._message = "Эта клавиша уже назначена для другого действия"
                self._message_target = target
        self._safe_render()

    def _on_key(self, event):
        if not self._recording:
            if event.keysym == "Escape":
                if self._league_open:
                    self._league_open = False
                    self._safe_render()
                    return "break"
                self.close()
                return "break"
            return None
        if event.keysym == "Escape" and modifiers_pressed() == 0:
            self._cancel_recording()
            self._safe_render()
            return "break"
        if is_modifier_keysym(event.keysym):
            return "break"
        spec = spec_from_key(event.keysym, vk=getattr(event, "keycode", None))
        if not spec:
            if event.keysym == "Escape":
                self._cancel_recording()
                self._message = ""
            else:
                self._message = "Нужна F1–F24, спецклавиша или Ctrl/Alt/Shift+клавиша"
                self._message_target = self._recording_target or "scan"
            self._safe_render()
            return "break"
        self._finish_recording(spec)
        return "break"

    def _info_row(self, y, label, value) -> None:
        x0, x1 = 175, 583
        self._text(x0, y, label, "Segoe UI", 12.5, C_BODY)
        self._text(x1, y, value, "Segoe UI", 12, C_TEXT, anchor="ne")
        self._line(x0, y + 30, x1, y + 30, C_SEP)

    def _draw_prices(self, state: dict) -> None:
        x0 = 175
        self._text(x0, 92, "Цены", "Palatino Linotype", 15.5, C_TEXT, weight="bold")
        self._text(
            x0,
            117,
            "Курсы и время последнего обновления с poe.ninja.",
            "Segoe UI",
            11,
            C_MUTED,
        )
        self._draw_league_row(state)
        self._info_row(198, "Последнее обновление", format_fetched_at(state.get("fetched_at")))
        self._info_row(246, "Автообновление", interval_text(state.get("refresh_minutes", 10)))
        self._info_row(294, "Источник цен", "poe.ninja")

        busy = bool(state.get("prices_busy"))
        message = str(state.get("prices_message") or "").strip()
        label = "Обновляю…" if busy else "Обновить цены сейчас"
        self._button(175, 352, 357, 384, label, self._refresh_prices)
        if busy:
            self._text(175, 398, "Запрос отправлен — цены обновятся в фоне", "Segoe UI", 10, C_GOLD_BRIGHT)
        elif message:
            self._text(175, 398, message, "Segoe UI", 10, C_GOLD_BRIGHT, width=408)
        else:
            self._text(175, 398, "Курс и время появятся после ответа poe.ninja", "Segoe UI", 10, C_MUTED)
        if self._league_open:
            self._draw_league_dropdown(state)

    def _draw_league_row(self, state: dict) -> None:
        x0, x1 = 175, 583
        y0, y1 = 146, 180
        fx0 = x1 - 268
        current = str(state.get("league") or "") or "—"
        self._text(x0, 155, "Лига", "Segoe UI", 12.5, C_BODY)
        self._poly(
            fx0,
            y0,
            x1,
            y1,
            3,
            fill=C_CARD_SEL if self._league_open else C_DARK,
            outline=C_GOLD_BRIGHT if self._league_open else C_GOLD,
            width=1.2 if self._league_open else 1.0,
        )
        self._text(
            fx0 + 10,
            (y0 + y1) / 2.0,
            current,
            "Segoe UI",
            10.5,
            C_TEXT,
            anchor="w",
            width=225,
        )
        self._text(
            x1 - 10,
            (y0 + y1) / 2.0,
            "▴" if self._league_open else "▾",
            "Segoe UI",
            10,
            C_GOLD_BRIGHT if self._league_open else C_MUTED,
            anchor="e",
        )
        self._region(fx0, y0, x1, y1, self._toggle_league)
        self._line(x0, y1, x1, y1, C_SEP)

    def _league_window(self, state: dict) -> tuple[list[tuple[str, str]], int, int, int]:
        """Видимая часть списка лиг: options, scroll, visible, total."""
        options = league_options(state)
        total = len(options)
        scrollable = total > LEAGUE_MAX_ROWS
        visible = LEAGUE_MAX_VISIBLE if scrollable else total
        max_scroll = max(0, total - visible)
        scroll = max(0, min(int(self._league_scroll or 0), max_scroll))
        self._league_scroll = scroll
        return options, scroll, visible, total

    def _draw_league_dropdown(self, state: dict) -> None:
        x0, x1 = 175, 583
        fx0 = x1 - 268
        options, scroll, visible, total = self._league_window(state)
        current = state.get("league")
        scrollable = total > LEAGUE_MAX_ROWS
        top = 184
        arrow_h = LEAGUE_SCROLL_ROW_H if scrollable else 0
        rows_top = top + arrow_h + 2
        rows_h = visible * LEAGUE_ROW_H
        bottom = rows_top + rows_h + (arrow_h + 2 if scrollable else 0) + 2
        self._poly(fx0 - 2, top, x1 + 2, bottom, 3, fill=C_CARD, outline=C_GOLD_BRIGHT, width=1.2)
        if scrollable:
            max_scroll = max(0, total - visible)
            up_color = C_GOLD_BRIGHT if scroll > 0 else C_MUTED
            down_color = C_GOLD_BRIGHT if scroll < max_scroll else C_MUTED
            self._text(
                (fx0 + x1) / 2.0,
                top + arrow_h / 2.0 + 1,
                "▴",
                "Segoe UI",
                10,
                up_color,
                anchor="center",
            )
            if scroll > 0:
                self._region(fx0, top, x1, top + arrow_h, lambda: self._scroll_leagues(-1))
            down_y = rows_top + rows_h + 1
            self._text(
                (fx0 + x1) / 2.0,
                down_y + arrow_h / 2.0,
                "▾",
                "Segoe UI",
                10,
                down_color,
                anchor="center",
            )
            if scroll < max_scroll:
                self._region(fx0, down_y, x1, down_y + arrow_h, lambda: self._scroll_leagues(1))
        for index, (league_id, label) in enumerate(options[scroll:scroll + visible]):
            ry0 = rows_top + index * LEAGUE_ROW_H
            ry1 = ry0 + LEAGUE_ROW_H
            active = league_id == current
            if active:
                self._diamond(fx0 + 8, (ry0 + ry1) / 2.0, 2.6, fill=C_GOLD_BRIGHT)
            self._text(
                fx0 + 18,
                (ry0 + ry1) / 2.0,
                label,
                "Segoe UI",
                10.5,
                C_GOLD_BRIGHT if active else C_BODY,
                anchor="w",
                weight="bold" if active else "normal",
                width=225,
            )
            self._region(fx0, ry0, x1, ry1, lambda lid=league_id: self._choose_league(lid))

    def _scroll_leagues(self, delta: int) -> None:
        state = self._state()
        _options, scroll, visible, total = self._league_window(state)
        max_scroll = max(0, total - visible)
        new_scroll = max(0, min(max_scroll, scroll + delta))
        if new_scroll != self._league_scroll:
            self._league_scroll = new_scroll
            self._safe_render()

    def _toggle_league(self) -> None:
        if self._recording:
            self._cancel_recording()
        self._league_open = not self._league_open
        if self._league_open:
            self._league_scroll = 0
        self._safe_render()

    def _choose_league(self, league_id: str) -> None:
        self._league_open = False
        state = self._state()
        if league_id == state.get("league"):
            self._safe_render()
            return
        if self._on_league_change is not None:
            try:
                self._on_league_change(league_id)
            except Exception:
                pass
        self._safe_render()

    def _refresh_prices(self) -> None:
        state = self._state()
        if state.get("prices_busy"):
            return
        if self._on_refresh_prices is not None:
            try:
                self._on_refresh_prices()
            except Exception:
                pass
        self._safe_render()

    def _update_button_action(self, state: dict):
        label, kind = update_button_action(state)
        if kind == "apply":
            return label, self._apply_update
        if kind == "check":
            return label, self._check_updates
        return label, lambda: None

    def _draw_updates(self, state: dict) -> None:
        x0 = 175
        self._text(x0, 92, "Обновления", "Palatino Linotype", 15.5, C_TEXT, weight="bold")
        self._text(
            x0,
            117,
            "Проверка новых версий PriceLens.",
            "Segoe UI",
            11,
            C_MUTED,
        )
        self._info_row(150, "Текущая версия", f"v{state.get('version') or self._version}")
        latest = state.get("latest_version") or ""
        if state.get("update_available") and latest:
            available_text = f"v{latest}"
        else:
            available_text = "нет"
        self._info_row(198, "Доступно обновление", available_text)
        check_min = state.get("update_check_minutes", 60)
        try:
            check_value = int(float(check_min))
        except (TypeError, ValueError):
            check_value = 60
        self._info_row(
            246,
            "Проверять автоматически",
            f"раз в {check_value} {_plural(check_value, 'минуту', 'минуты', 'минут')}",
        )
        self._text(x0, 294, "Проверять обновления", "Segoe UI", 12.5, C_BODY)
        self._text(
            x0,
            314,
            "Применяется сразу",
            "Segoe UI",
            10,
            C_MUTED,
        )
        self._draw_toggle(543, 298, bool(state.get("updates_enabled", True)), self._toggle_updates)
        self._line(x0, 336, 583, 336, C_SEP)

        status = str(state.get("update_status") or "").strip()
        label, callback = self._update_button_action(state)
        btn_x1 = max(367, min(583, 223 + int(len(label) * 8.5)))
        self._button(175, 356, btn_x1, 388, label, callback)
        if status:
            self._text(175, 402, status, "Segoe UI", 10, C_MUTED, width=408)

    def _check_updates(self) -> None:
        if self._on_check_updates is not None:
            try:
                self._on_check_updates()
            except Exception:
                pass
        self._safe_render()

    def _apply_update(self) -> None:
        if self._on_apply_update is not None:
            try:
                self._on_apply_update()
            except Exception:
                pass
        self._safe_render()

    def _changelog(self) -> list[dict]:
        if self._changelog_entries is None:
            self._changelog_entries = load_changelog(self._changelog_path)
        return self._changelog_entries

    def _draw_changes(self, x0: float, y0: float, w: float, h: float, entries: list[dict]) -> None:
        tk = self._tk
        frame = tk.Frame(self.canvas, bg=C_CARD, highlightthickness=0, bd=0)
        self._changes_frame = frame
        text = tk.Text(
            frame,
            bg=C_CARD,
            fg=C_BODY,
            bd=0,
            highlightthickness=0,
            relief="flat",
            wrap="word",
            padx=self._p(10),
            pady=self._p(8),
            cursor="arrow",
            font=self._font("Segoe UI", 10.5),
        )
        scrollbar = tk.Scrollbar(
            frame,
            orient="vertical",
            command=text.yview,
            width=max(4, self._p(8)),
            bd=0,
            highlightthickness=0,
            relief="flat",
            elementborderwidth=0,
            bg=C_CARD_LINE,
            troughcolor=C_CARD,
            activebackground=C_GOLD,
        )
        text.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        text.pack(side="left", fill="both", expand=True)
        text.tag_configure(
            "version",
            font=self._font("Palatino Linotype", 13, "bold"),
            foreground=C_NAME,
            spacing1=self._p(10),
            spacing3=self._p(2),
        )
        text.tag_configure("first", spacing1=0)
        text.tag_configure(
            "group",
            font=self._font("Segoe UI", 10, "bold"),
            foreground=C_GOLD_BRIGHT,
            spacing1=self._p(6),
            spacing3=self._p(1),
        )
        text.tag_configure("item", font=self._font("Segoe UI", 10.5), foreground=C_BODY, spacing1=self._p(2))
        text.tag_configure("empty", font=self._font("Segoe UI", 10.5), foreground=C_MUTED)
        if not entries:
            text.insert("end", "История изменений недоступна: файл CHANGELOG.md не найден.", "empty")
        else:
            for index, entry in enumerate(entries):
                tags = ("version", "first") if index == 0 else ("version",)
                text.insert("end", format_version_heading(entry) + "\n", tags)
                for group in entry["groups"]:
                    if group["title"]:
                        text.insert("end", group["title"] + "\n", "group")
                    for item in group["items"]:
                        text.insert("end", f"• {item}\n", "item")
        text.configure(state="disabled")
        text.bind("<MouseWheel>", self._on_wheel)
        self._changes_text = text
        self.canvas.create_window(
            self._p(x0),
            self._p(y0),
            window=frame,
            anchor="nw",
            width=self._p(w),
            height=self._p(h),
            tags=("ui",),
        )

    def _draw_about(self, state: dict) -> None:
        x0, x1 = 175, 583
        self._text(x0, 92, "О программе", "Palatino Linotype", 15.5, C_TEXT, weight="bold")
        self._diamond(186, 133, 6.5, fill=C_NAME)
        self._text(202, 133, "PriceLens", "Palatino Linotype", 21, C_NAME, anchor="w", weight="bold")
        version = state.get("version") or self._version
        if version:
            self._text(x1, 136, f"v{version}", "Segoe UI", 10.5, C_MUTED, anchor="e")
        self._text(
            x0,
            158,
            "Подсказка цен для Path of Exile 2 · цены и курсы poe.ninja",
            "Segoe UI",
            10.5,
            C_MUTED,
            width=408,
        )
        self._text(
            x0,
            176,
            "This product isn't affiliated with or endorsed by Grinding Gear Games in any way.",
            "Segoe UI",
            9,
            C_MUTED,
            width=408,
        )
        self._text(x0, 198, "Исходный код и релизы:", "Segoe UI", 10, C_MUTED)
        self._text(x0, 213, GITHUB_URL, "Segoe UI", 11.5, C_TEXT)
        self._line(x0, 229, x0 + 290, 229, "#7c6a49")
        self._region(x0, 198, x0 + 300, 234, lambda: self._open_url(GITHUB_URL))
        self._line(x0, 242, x1, 242, C_SEP)
        self._text(x0, 250, "ИСТОРИЯ ИЗМЕНЕНИЙ", "Segoe UI", 9.5, C_GOLD, weight="bold")
        self._text(x1, 251, "прокрутка — колесо мыши", "Segoe UI", 9, C_MUTED, anchor="ne")
        self._draw_changes(x0, 266, x1 - x0, PANEL_H - 58 - 266, self._changelog())

    def _open_url(self, url: str) -> None:
        if self._on_open_url is not None:
            try:
                self._on_open_url(url)
            except Exception:
                pass

    def _on_press(self, event) -> None:
        try:
            self.window.focus_force()
        except Exception:
            pass
        lx = event.x / self._scale
        ly = event.y / self._scale
        hit = None
        for x0, y0, x1, y1, callback in reversed(self._regions):
            if x0 <= lx <= x1 and y0 <= ly <= y1:
                hit = callback
                break
        if hit is not None:
            hit()
            return
        if self._recording:
            return
        if event.y < self._p(66):
            try:
                self._drag = (event.x_root - self.window.winfo_x(), event.y_root - self.window.winfo_y())
            except Exception:
                self._drag = None

    def _on_drag(self, event) -> None:
        if self._drag is None:
            return
        dx, dy = self._drag
        try:
            self.window.geometry(f"+{event.x_root - dx}+{event.y_root - dy}")
        except Exception:
            pass

    def _on_release(self, event) -> None:
        self._drag = None

    def _on_motion(self, event) -> None:
        lx = event.x / self._scale
        ly = event.y / self._scale
        over = False
        for x0, y0, x1, y1, _callback in self._regions:
            if x0 <= lx <= x1 and y0 <= ly <= y1:
                over = True
                break
        if over != self._hover_regions:
            self._hover_regions = over
            try:
                self.canvas.configure(cursor="hand2" if over else "")
            except Exception:
                pass

    def _schedule_poll(self) -> None:
        try:
            self._poll_job = self.window.after(1000, self._poll)
        except Exception:
            self._poll_job = None

    def _poll(self) -> None:
        self._poll_job = None
        if self._closed:
            return
        try:
            if not self.window.winfo_exists():
                return
            state = self._state()
            if self._signature(state) != self._last_sig and not self._recording:
                self._render()
            else:
                self._last_sig = self._signature(state)
        except Exception:
            pass
        self._schedule_poll()

    def focus(self) -> None:
        try:
            self.window.deiconify()
            self.window.lift()
            self.window.focus_force()
        except Exception:
            pass

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self._poll_job is not None:
            try:
                self.window.after_cancel(self._poll_job)
            except Exception:
                pass
            self._poll_job = None
        if self._mouse_job is not None:
            try:
                self.window.after_cancel(self._mouse_job)
            except Exception:
                pass
            self._mouse_job = None
        try:
            self.window.grab_release()
        except Exception:
            pass
        try:
            self.window.destroy()
        except Exception:
            pass
        if self._on_close is not None:
            try:
                self._on_close()
            except Exception:
                pass
