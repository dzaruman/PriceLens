from __future__ import annotations

import queue
import textwrap
from dataclasses import dataclass
from datetime import datetime

from pricelens.item_text import Item
from pricelens.mod_stats import ModStats

BG_KEY = "#010203"
BG_PANEL = "#12141c"
FG_TEXT = "#f7e8c5"
NAME_FG = "#d6b470"
MUTED_FG = "#8d8374"
BODY_FG = "#c7b79b"
C_GOLD = "#ab8650"
C_GOLD_BRIGHT = "#e8c684"
C_CARD = "#1b170f"
C_CARD_LINE = "#3d3220"
C_DARK = "#080d12"
C_SEP = "#2a2214"

PANEL_W = 380
HEADER_H = 88
FOOTER_H = 128
ROWS_TOP_PAD = 8
ROW_GAP = 5
ROW_LINE_HEIGHT = 19
ROW_PY = 9
ROW_MAX_LINES = 3
META_HEIGHT = 15
TEXT_WRAP_CHARS = 24
MAX_ROWS_AREA_FRAC = 0.74
FIELD_W = 48
FIELD_H = 26
FIELD_GAP = 6
FIELD_LABEL_W = 20

LISTING_W = 472
LISTING_HEADER_H = 74
LISTING_ROW_H = 27
LISTING_BOTTOM_PAD = 10
LISTING_MAX_ROWS = 15
LISTING_EMPTY_H = 42

_MATCH_KINDS = ("implicit", "enchant", "fractured", "desecrated", "rune")

_KIND_LABELS = {
    "explicit": ("явный", "explicit"),
    "implicit": ("неявный", "implicit"),
    "enchant": ("зачарование", "enchant"),
    "fractured": ("расколотый", "fractured"),
    "desecrated": ("осквернённый", "desecrated"),
    "rune": ("руна", "rune"),
}

_AFFIX_LABELS = {
    "prefix": ("префикс", "prefix"),
    "suffix": ("суффикс", "suffix"),
}

LISTING_COLUMNS = (
    ("price", 14, 154),
    ("ilvl", 170, 38),
    ("indexed", 210, 92),
    ("seller", 304, 154),
)


def _lang_code(language) -> str:
    return "en" if str(language or "").strip().lower().startswith("en") else "ru"


def format_number(value) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value or "")
    if number.is_integer():
        return str(int(number))
    return f"{number:.4f}".rstrip("0").rstrip(".")


def parse_number(text) -> float | None:
    raw = str(text or "").strip().replace(",", ".")
    if not raw:
        return None
    try:
        return float(raw)
    except ValueError:
        return None


@dataclass
class ModOption:
    text: str
    raw: str = ""
    kind: str = "explicit"
    affix: str = ""
    tier: int | None = None
    stat_id: str = ""
    matched: bool = False
    selected: bool = False
    value: float | None = None
    better: int = 1
    placeholders: int = 1
    min_text: str = ""
    max_text: str = ""


def build_mod_options(item: Item | None, mod_stats: ModStats | None, language: str = "ru") -> list[ModOption]:
    if item is None:
        return []
    lang = _lang_code(language)
    stats = mod_stats or ModStats()
    options: list[ModOption] = []
    for mod in item.mods:
        kind = mod.kind if mod.kind in _MATCH_KINDS else "explicit"
        match = stats.match(mod.text, lang, kind)
        if match is None and mod.raw:
            match = stats.match(mod.raw, lang, kind)
        value = mod.values[0] if mod.values else None
        better = match.better if match else 1
        placeholders = match.placeholders if match else 1
        min_text = ""
        max_text = ""
        if match and value is not None and placeholders == 1 and better != 0:
            if better < 0:
                max_text = format_number(value)
            else:
                min_text = format_number(value)
        options.append(
            ModOption(
                text=mod.text,
                raw=mod.raw,
                kind=mod.kind,
                affix=mod.affix,
                tier=mod.tier,
                stat_id=match.stat_id if match else "",
                matched=bool(match),
                selected=bool(match),
                value=value,
                better=better,
                placeholders=placeholders,
                min_text=min_text,
                max_text=max_text,
            )
        )
    return options


def selected_stat_ids(options) -> set[str]:
    ids = set()
    for option in options or []:
        if option.matched and option.selected and option.stat_id:
            ids.add(option.stat_id)
    return ids


def selected_filters(options) -> list[dict]:
    out: list[dict] = []
    seen: set[str] = set()
    for option in options or []:
        if option.matched and option.selected and option.stat_id:
            if option.stat_id in seen:
                continue
            seen.add(option.stat_id)
            out.append(
                {
                    "stat_id": option.stat_id,
                    "min": parse_number(option.min_text),
                    "max": parse_number(option.max_text),
                }
            )
        elif not option.matched:
            out.append(
                {
                    "stat_id": "",
                    "unmatched": True,
                    "text": option.text,
                    "min": parse_number(option.min_text),
                    "max": parse_number(option.max_text),
                }
            )
    return out


def default_price_text(result) -> str:
    price = getattr(result, "price_div", None)
    if price is not None and price > 0:
        return f"{price:.2f} div"
    return ""


def default_info_text(result, language: str = "ru") -> str:
    lang = _lang_code(language)
    total = int(getattr(result, "total", 0) or 0)
    matched = int(getattr(result, "matched_mods", 0) or 0)
    total_mods = int(getattr(result, "total_mods", 0) or 0)
    parts = []
    if total > 0:
        parts.append(f"Лотов: {total}" if lang == "ru" else f"Listings: {total}")
        if total_mods:
            parts.append(f"Модов: {matched}/{total_mods}" if lang == "ru" else f"Mods: {matched}/{total_mods}")
        if getattr(result, "plan", "") == "base":
            parts.append("Без модов" if lang == "ru" else "Without mods")
    return " · ".join(parts)


def _plural_ru(value: int, one: str, few: str, many: str) -> str:
    n = abs(int(value))
    if 11 <= n % 100 <= 14:
        return many
    if n % 10 == 1:
        return one
    if 2 <= n % 10 <= 4:
        return few
    return many


def format_indexed(value, language: str = "ru", now=None) -> str:
    text = str(value or "").strip()
    if not text:
        return "—"
    lang = _lang_code(language)
    try:
        moment = datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone()
    except (TypeError, ValueError):
        return text[:16]
    reference = now if now is not None else datetime.now(moment.tzinfo)
    try:
        seconds = max(0, int((reference - moment).total_seconds()))
    except Exception:
        return moment.strftime("%d.%m %H:%M")
    minutes = seconds // 60
    hours = minutes // 60
    days = hours // 24
    if lang == "en":
        if minutes < 1:
            return "just now"
        if minutes < 60:
            return f"{minutes} min ago"
        if hours < 24:
            return f"{hours} h ago"
        return f"{days} d ago"
    if minutes < 1:
        return "только что"
    if minutes < 60:
        return f"{minutes} {_plural_ru(minutes, 'минуту', 'минуты', 'минут')} назад"
    if hours < 24:
        return f"{hours} {_plural_ru(hours, 'час', 'часа', 'часов')} назад"
    return f"{days} {_plural_ru(days, 'день', 'дня', 'дней')} назад"


def _fit(text: str, limit: int) -> str:
    value = str(text or "")
    if len(value) <= limit:
        return value
    return value[: max(0, limit - 1)].rstrip() + "…"


def _left_button_pressed() -> bool:
    try:
        import ctypes

        return bool(ctypes.windll.user32.GetAsyncKeyState(0x01) & 0x8000)
    except Exception:
        return False


def _cursor_screen_pos():
    try:
        import win32api

        x, y = win32api.GetCursorPos()
        return int(x), int(y)
    except Exception:
        return None


def _point_in_window(window, x: int, y: int) -> bool:
    try:
        wx = window.winfo_rootx()
        wy = window.winfo_rooty()
        ww = window.winfo_width()
        wh = window.winfo_height()
        return wx <= x < wx + ww and wy <= y < wy + wh
    except Exception:
        return False


class ListingWindow:
    def __init__(self, parent, language: str = "ru", on_close=None, on_move=None) -> None:
        import tkinter as tk

        self._tk = tk
        self._parent = parent
        self._language = _lang_code(language)
        self._on_close = on_close
        self._on_move = on_move
        self._scale = self._detect_scale(parent)
        self._cw = max(1, int(round(LISTING_W * self._scale)))
        self._currency_cache: dict[str, str] = {}
        self._rows: list[dict] = []
        self._status = ""
        self._searching = False
        self._closed = False
        self._drag = None
        self._close_rect = None
        self._hover_row: int | None = None
        self._preview: ListingPreview | None = None
        self._preview_row: int | None = None
        self._ch = max(1, int(round(self._logical_height() * self._scale)))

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
            width=self._cw,
            height=self._ch,
            bg=BG_KEY,
            highlightthickness=0,
            bd=0,
        )
        self.canvas.pack()
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Leave>", self._on_leave)
        self.window.bind("<KeyPress-Shift_L>", self._on_shift)
        self.window.bind("<KeyPress-Shift_R>", self._on_shift)
        self.window.bind("<KeyRelease-Shift_L>", self._on_shift_release)
        self.window.bind("<KeyRelease-Shift_R>", self._on_shift_release)
        self._poll_job = None
        self._schedule_shift_poll()

    @staticmethod
    def _detect_scale(parent) -> float:
        try:
            value = float(parent.winfo_fpixels("1i")) / 96.0
            if 0.75 <= value <= 4.0:
                return value
        except Exception:
            pass
        return 1.0

    def _p(self, value: float) -> int:
        return max(1, int(round(float(value) * self._scale)))

    def _logical_height(self) -> float:
        if self._rows:
            count = min(len(self._rows), LISTING_MAX_ROWS)
            return LISTING_HEADER_H + count * LISTING_ROW_H + LISTING_BOTTOM_PAD
        return LISTING_HEADER_H + LISTING_EMPTY_H + LISTING_BOTTOM_PAD

    def width_px(self) -> int:
        return self._cw

    def height_px(self) -> int:
        return self._ch

    def update_content(self, rows=None, status: str = "", searching: bool = False) -> None:
        if rows is not None:
            self._rows = [row for row in rows if isinstance(row, dict)]
            self._hover_row = None
            self._hide_preview()
        self._status = str(status or "")
        self._searching = bool(searching)
        new_h = max(1, int(round(self._logical_height() * self._scale)))
        if new_h != self._ch:
            self._ch = new_h
            try:
                self.canvas.configure(height=self._ch)
            except Exception:
                pass
        self._render()

    def set_geometry(self, x: int, y: int) -> None:
        try:
            self.window.geometry(f"{self._cw}x{self._ch}+{int(x)}+{int(y)}")
        except Exception:
            pass

    def show(self) -> None:
        try:
            self.window.deiconify()
            self.window.lift()
        except Exception:
            pass

    def is_open(self) -> bool:
        if self._closed:
            return False
        try:
            return bool(self.window.winfo_exists())
        except Exception:
            return False

    def _font_spec(self, size: float, weight: str = "normal", family: str = "Palatino Linotype"):
        return (family, -self._p(size), weight)

    def _text(self, x, y, text, family, size, fill, anchor="nw", weight="normal", width=None):
        options = {
            "text": str(text),
            "font": self._font_spec(size, weight, family),
            "fill": fill,
            "anchor": anchor,
            "tags": ("ui",),
        }
        if width:
            options["width"] = self._p(width)
        return self.canvas.create_text(self._p(x), self._p(y), **options)

    def _poly(self, x0, y0, x1, y1, cut, fill="", outline="", width=1.0):
        points = [
            (x0 + cut, y0),
            (x1 - cut, y0),
            (x1, y0 + cut),
            (x1, y1 - cut),
            (x1 - cut, y1),
            (x0 + cut, y1),
            (x0, y1 - cut),
            (x0, y0 + cut),
        ]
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
            self._p(x0), self._p(y0), self._p(x1), self._p(y1),
            fill=fill,
            width=max(1, self._p(width)),
            tags=("ui",),
        )

    def _render(self) -> None:
        try:
            if not self.window.winfo_exists():
                return
        except Exception:
            return
        self.canvas.delete("ui")
        W = self._cw / self._scale
        H = self._ch / self._scale
        self._poly(0.5, 0.5, W - 0.5, H - 0.5, 8, fill=BG_PANEL, outline="#ab8650", width=1.4)
        self._poly(4, 4, W - 4, H - 4, 6, fill="", outline="#54442a", width=1.0)

        title = "Найденные предметы" if self._language == "ru" else "Listings"
        self._text(16, 12, title, "Palatino Linotype", 13.5, NAME_FG, weight="bold")
        cx, cy, r = W - 26, 26, 5.5
        self._line(cx - r, cy - r, cx + r, cy + r, NAME_FG, 1.4)
        self._line(cx - r, cy + r, cx + r, cy - r, NAME_FG, 1.4)
        self._close_rect = (cx - 12, cy - 12, cx + 12, cy + 12)

        header_labels = self._column_headers()
        for (key, x, width), label in zip(LISTING_COLUMNS, header_labels):
            self._text(x, 41, label, "Palatino Linotype", 10, MUTED_FG, weight="bold")
        self._line(14, 62, W - 14, 62, C_SEP, 1.0)

        if self._searching and not self._rows:
            self._text(W / 2, LISTING_HEADER_H + LISTING_EMPTY_H / 2,
                       "Ищу цену…" if self._language == "ru" else "Checking price…",
                       "Palatino Linotype", 12.5, BODY_FG, anchor="center")
        elif not self._rows:
            status = self._status or ("Ничего не найдено" if self._language == "ru" else "No listings found")
            self._text(W / 2, LISTING_HEADER_H + LISTING_EMPTY_H / 2,
                       status, "Palatino Linotype", 12.5, MUTED_FG, anchor="center")
        else:
            y = LISTING_HEADER_H
            for index, row in enumerate(self._rows[:LISTING_MAX_ROWS]):
                if index == self._hover_row:
                    self._poly(8, y, W - 8, y + LISTING_ROW_H - 2, 3, fill="#1b170f", outline="#5c4b2f", width=1.0)
                elif index % 2 == 1:
                    self._poly(8, y, W - 8, y + LISTING_ROW_H - 2, 3, fill="#0f151c")
                values = self._row_values(row)
                for (_key, x, width), value in zip(LISTING_COLUMNS, values):
                    self._text(x, y + LISTING_ROW_H / 2 - 1, value, "Palatino Linotype", 11, FG_TEXT, anchor="w")
                y += LISTING_ROW_H
            hint = "Shift — предмет" if self._language == "ru" else "Shift — item"
            hint_color = C_GOLD_BRIGHT if self._hover_row is not None else MUTED_FG
            self._text(W - 44, 17, hint, "Palatino Linotype", 10, hint_color, anchor="e")

    def _column_headers(self) -> list[str]:
        if self._language == "ru":
            return ["Цена", "Уровень", "Выставлен", "Продавец"]
        return ["Price", "Level", "Listed", "Seller"]

    def _row_values(self, row: dict) -> list[str]:
        price = _fit(row.get("price") or "—", 21)
        ilvl = row.get("ilvl")
        level = "—" if ilvl in (None, "") else str(ilvl)
        when = _fit(format_indexed(row.get("indexed"), self._language), 14)
        seller = _fit(row.get("seller") or "—", 21)
        return [price, level, when, seller]

    def _row_at(self, ly: float) -> int | None:
        if ly < LISTING_HEADER_H:
            return None
        index = int((ly - LISTING_HEADER_H) // LISTING_ROW_H)
        if 0 <= index < min(len(self._rows), LISTING_MAX_ROWS):
            return index
        return None

    def _shift_down(self) -> bool:
        try:
            import ctypes

            return bool(ctypes.windll.user32.GetAsyncKeyState(0x10) & 0x8000)
        except Exception:
            return False

    def _on_motion(self, event) -> None:
        ly = event.y / self._scale
        index = self._row_at(ly)
        if index != self._hover_row:
            self._hover_row = index
            self._render()
        self._update_preview()

    def _on_leave(self, event) -> None:
        if self._hover_row is not None:
            self._hover_row = None
            try:
                self._render()
            except Exception:
                pass
        self._hide_preview()

    def _on_shift(self, event) -> None:
        self._update_preview()

    def _on_shift_release(self, event) -> None:
        self._hide_preview()

    def _schedule_shift_poll(self) -> None:
        try:
            self._poll_job = self.window.after(90, self._poll_shift)
        except Exception:
            self._poll_job = None

    def _poll_shift(self) -> None:
        self._poll_job = None
        if self._closed:
            return
        try:
            shift = self._shift_down()
            if self._hover_row is not None and shift:
                self._update_preview()
            elif self._preview_row is not None:
                self._hide_preview()
        except Exception:
            pass
        self._schedule_shift_poll()

    def _update_preview(self) -> None:
        if self._closed or self._hover_row is None or not self._shift_down():
            self._hide_preview()
            return
        rows = self._rows[:LISTING_MAX_ROWS]
        if not (0 <= self._hover_row < len(rows)):
            self._hide_preview()
            return
        preview_open = self._preview is not None and self._preview.is_open() and self._preview.is_visible()
        if preview_open and self._preview_row == self._hover_row:
            return
        row = rows[self._hover_row]
        try:
            if self._preview is None or not self._preview.is_open():
                self._preview = ListingPreview(self._parent)
            self._preview.set_data(row.get("preview") or {}, self._language)
            anchor_y = (self._hover_row * LISTING_ROW_H + LISTING_HEADER_H + LISTING_ROW_H // 2) * self._scale
            self._preview.show_beside(self.window, anchor_y)
            self._preview_row = self._hover_row
        except Exception:
            self._hide_preview()

    def _hide_preview(self) -> None:
        self._preview_row = None
        preview = self._preview
        if preview is None:
            return
        try:
            preview.hide()
        except Exception:
            pass

    def contains_screen_point(self, x: int, y: int) -> bool:
        if self.is_open() and _point_in_window(self.window, x, y):
            return True
        preview = self._preview
        if preview is not None and preview.is_visible() and preview.is_open():
            if _point_in_window(preview.window, x, y):
                return True
        return False

    def _on_press(self, event) -> None:
        lx = event.x / self._scale
        ly = event.y / self._scale
        if self._close_rect is not None:
            x0, y0, x1, y1 = self._close_rect
            if x0 <= lx <= x1 and y0 <= ly <= y1:
                self.close()
                return
        if ly < 42:
            try:
                self._drag = (event.x_root - self.window.winfo_rootx(), event.y_root - self.window.winfo_rooty())
            except Exception:
                self._drag = None

    def _on_drag(self, event) -> None:
        if self._drag is None:
            return
        dx, dy = self._drag
        nx = int(event.x_root - dx)
        ny = int(event.y_root - dy)
        try:
            self.window.geometry(f"+{nx}+{ny}")
        except Exception:
            pass
        if self._on_move is not None:
            try:
                self._on_move(nx, ny)
            except Exception:
                pass

    def _on_release(self, event) -> None:
        self._drag = None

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
        preview = self._preview
        self._preview = None
        if preview is not None:
            try:
                preview.close()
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


_RARITY_COLORS = {
    "normal": "#ffffff",
    "magic": "#8888ff",
    "rare": "#ffff77",
    "unique": "#af6025",
    "currency": "#aa9e6b",
    "gem": "#1ba29b",
    "divination": "#0f8d7e",
    "quest": "#e0c33c",
}

_PREVIEW_W = 330
_PREVIEW_HEADER_H = 68
_PREVIEW_PAD = 14
_PREVIEW_FOOTER_H = 34
_PREVIEW_LINE_H = 18
_PREVIEW_MAX_LINES = 12


class ListingPreview:
    def __init__(self, parent) -> None:
        import tkinter as tk

        self._tk = tk
        self._parent = parent
        self._scale = self._detect_scale(parent)
        self._cw = max(1, int(round(_PREVIEW_W * self._scale)))
        self._ch = max(1, int(round(260 * self._scale)))
        self._closed = False
        self._visible = False
        self._data: dict = {}
        self._language = "ru"

        self.window = tk.Toplevel(parent)
        self.window.withdraw()
        self.window.overrideredirect(True)
        self.window.configure(bg=BG_KEY)
        try:
            self.window.attributes("-topmost", True)
            self.window.attributes("-transparentcolor", BG_KEY)
        except Exception:
            pass
        self.canvas = tk.Canvas(
            self.window,
            width=self._cw,
            height=self._ch,
            bg=BG_KEY,
            highlightthickness=0,
            bd=0,
        )
        self.canvas.pack()

    @staticmethod
    def _detect_scale(parent) -> float:
        try:
            value = float(parent.winfo_fpixels("1i")) / 96.0
            if 0.75 <= value <= 4.0:
                return value
        except Exception:
            pass
        return 1.0

    def _p(self, value: float) -> int:
        return max(1, int(round(float(value) * self._scale)))

    def is_open(self) -> bool:
        if self._closed:
            return False
        try:
            return bool(self.window.winfo_exists())
        except Exception:
            return False

    def is_visible(self) -> bool:
        return not self._closed and self._visible

    def hide(self) -> None:
        if self._closed or not self._visible:
            return
        self._visible = False
        try:
            self.window.withdraw()
        except Exception:
            pass

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self.window.destroy()
        except Exception:
            pass

    def _font_spec(self, size: float, weight: str = "normal"):
        return ("Palatino Linotype", -self._p(size), weight)

    def set_data(self, data: dict, language: str = "ru") -> None:
        self._data = data if isinstance(data, dict) else {}
        self._language = _lang_code(language)
        lines = self._build_lines()
        content_h = _PREVIEW_HEADER_H + max(1, len(lines)) * _PREVIEW_LINE_H + _PREVIEW_FOOTER_H + _PREVIEW_PAD
        new_h = max(1, int(round(content_h * self._scale)))
        if new_h != self._ch:
            self._ch = new_h
            try:
                self.canvas.configure(height=self._ch)
            except Exception:
                pass
        self._render(lines)

    def _build_lines(self) -> list[tuple[str, str]]:
        data = self._data
        rarity = str(data.get("rarity") or "").lower()
        if rarity == "magic":
            explicit_color = "#8888ff"
        elif rarity in ("rare", "unique"):
            explicit_color = "#ffffff"
        else:
            explicit_color = "#c7b79b"
        lines: list[tuple[str, str]] = []
        mods = data.get("mods") if isinstance(data.get("mods"), list) else []
        for mod in mods:
            if not isinstance(mod, dict):
                continue
            text = str(mod.get("text") or "").strip()
            if not text:
                continue
            kind = str(mod.get("type") or "explicit")
            if kind == "enchant":
                color = "#b4b4ff"
            elif kind in ("implicit", "rune"):
                color = "#a3a3a3"
            elif kind == "fractured":
                color = "#a29162"
            elif kind == "desecrated":
                color = "#c25d38"
            elif kind == "status":
                color = "#c25d38" if "Оскверн" in text else "#8d8374"
            else:
                color = explicit_color
            lines.append((_fit(text, 36), color))
        if not lines:
            lines.append(("Без модов" if self._language == "ru" else "No mods", "#8d8374"))
        if len(lines) > _PREVIEW_MAX_LINES:
            lines = lines[:_PREVIEW_MAX_LINES - 1] + [("…", "#8d8374")]
        return lines

    def _render(self, lines) -> None:
        try:
            if not self.window.winfo_exists():
                return
        except Exception:
            return
        self.canvas.delete("ui")
        W = self._cw / self._scale
        H = self._ch / self._scale
        data = self._data
        rarity = str(data.get("rarity") or "normal").lower()
        name_color = _RARITY_COLORS.get(rarity, "#ffffff")
        self._poly(0.5, 0.5, W - 0.5, H - 0.5, 6, fill="#0d1117", outline="#ab8650", width=1.2)

        name = str(data.get("name") or data.get("base") or "Item")
        self._text_extent(14, 12, _fit(name, 32), 13.5, name_color, "bold")
        base = str(data.get("base") or "")
        if base and base != name:
            self._text_extent(14, 37, _fit(base, 38), 10.5, name_color)
        self._line(10, _PREVIEW_HEADER_H - 8, W - 10, _PREVIEW_HEADER_H - 8, "#2a2214", 1.0)

        y = _PREVIEW_HEADER_H
        for text, color in lines:
            self._text_extent(14, y, text, 10.5, color)
            y += _PREVIEW_LINE_H

        price, time_text, seller = self._footer_parts(data)
        footer_y = H - _PREVIEW_FOOTER_H + 9
        self._line(10, H - _PREVIEW_FOOTER_H, W - 10, H - _PREVIEW_FOOTER_H, "#2a2214", 1.0)
        parts = [part for part in (price, time_text, seller) if part]
        footer = "  ·  ".join(parts)
        self._text_extent(14, footer_y, _fit(footer, 48), 10.0, "#c7b79b")

    def _footer_parts(self, data: dict) -> tuple[str, str, str]:
        price = str(data.get("price") or "")
        indexed = data.get("indexed")
        when = format_indexed(indexed, self._language) if indexed else ""
        seller = str(data.get("seller") or "")
        return price, when, seller

    def _text_extent(self, x: float, y: float, text: str, size: float, fill: str, weight: str = "normal") -> None:
        self.canvas.create_text(
            self._p(x), self._p(y),
            text=str(text),
            font=self._font_spec(size, weight),
            fill=fill,
            anchor="nw",
            tags=("ui",),
        )

    def _poly(self, x0, y0, x1, y1, cut, fill="", outline="", width=1.0):
        points = [
            (x0 + cut, y0), (x1 - cut, y0), (x1, y0 + cut), (x1, y1 - cut),
            (x1 - cut, y1), (x0 + cut, y1), (x0, y1 - cut), (x0, y0 + cut),
        ]
        flat = []
        for px, py in points:
            flat.extend((self._p(px), self._p(py)))
        self.canvas.create_polygon(
            *flat, fill=fill, outline=outline,
            width=max(1, self._p(width)) if outline else 0, tags=("ui",),
        )

    def _line(self, x0, y0, x1, y1, fill, width=1.0):
        self.canvas.create_line(
            self._p(x0), self._p(y0), self._p(x1), self._p(y1),
            fill=fill, width=max(1, self._p(width)), tags=("ui",),
        )

    def show_beside(self, anchor_window, anchor_y: float) -> None:
        try:
            from pricelens.screen import monitor_rect_for_point

            anchor_window.update_idletasks()
            ax = anchor_window.winfo_rootx()
            ay = anchor_window.winfo_rooty()
            aw = anchor_window.winfo_width()
            ah = anchor_window.winfo_height()
            mon_left, mon_top, mon_w, mon_h = monitor_rect_for_point(ax, ay)
            x = ax - self._cw - 8
            if x < mon_left:
                x = ax + aw + 8
                if x + self._cw > mon_left + mon_w:
                    x = max(mon_left, mon_left + mon_w - self._cw)
            y = int(ay + anchor_y - self._ch / 2)
            y = max(mon_top, min(y, mon_top + mon_h - self._ch))
            self.window.geometry(f"{self._cw}x{self._ch}+{int(x)}+{int(y)}")
            self.window.deiconify()
            self.window.lift()
            self._visible = True
        except Exception:
            pass


class ModMenuWindow:
    def __init__(
        self,
        parent,
        *,
        title: str,
        subtitle: str = "",
        language: str = "ru",
        options=None,
        on_search=None,
        on_close=None,
        on_open_url=None,
        price_text_fn=None,
        info_text_fn=None,
        cursor=None,
        version: str = "",
    ) -> None:
        import tkinter as tk

        self._tk = tk
        self._parent = parent
        self._title = str(title or "PriceLens")
        self._subtitle = str(subtitle or "")
        self._language = _lang_code(language)
        self._options = list(options or [])
        self._on_search = on_search
        self._on_close = on_close
        self._on_open_url = on_open_url
        self._price_text_fn = price_text_fn
        self._info_text_fn = info_text_fn
        self._version = version
        self._cursor = cursor

        self._queue: queue.Queue = queue.Queue()
        self._result = None
        self._search_in_flight = False
        self._closed = False
        self._scroll = 0.0
        self._drag = None
        self._regions: list = []
        self._hover_region = False
        self._poll_job = None
        self._entries: list = []
        self._listing: ListingWindow | None = None
        self._listing_offset: tuple[int, int] | None = None
        self._click_was_down = _left_button_pressed()

        self._scale = self._detect_scale(parent)
        self._cw = max(1, int(round(PANEL_W * self._scale)))

        self._content_h = self._layout_height()
        screen_h = self._screen_height()
        max_h_logical = max(160.0, screen_h * MAX_ROWS_AREA_FRAC)
        available_h = screen_h - 70.0 - HEADER_H - ROWS_TOP_PAD - FOOTER_H
        if available_h > 120.0:
            max_h_logical = min(max_h_logical, available_h)
        rows_area_h = min(self._content_h, max_h_logical)
        self._rows_area_h = max(0.0, rows_area_h)
        self._scroll_max = max(0.0, self._content_h - self._rows_area_h)
        self._h_logical = HEADER_H + ROWS_TOP_PAD + self._rows_area_h + FOOTER_H
        self._ch = max(1, int(round(self._h_logical * self._scale)))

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
            width=self._cw,
            height=self._ch,
            bg=BG_KEY,
            highlightthickness=0,
            bd=0,
        )
        self.canvas.pack()
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<MouseWheel>", self._on_wheel)
        self.window.bind("<KeyPress>", self._on_key)
        self.window.protocol("WM_DELETE_WINDOW", self.close)

        self._min_vars = []
        self._max_vars = []
        for option in self._options:
            min_var = tk.StringVar(master=self.window, value=option.min_text)
            max_var = tk.StringVar(master=self.window, value=option.max_text)
            min_var.trace_add("write", lambda *_a, o=option, v=min_var: setattr(o, "min_text", v.get()))
            max_var.trace_add("write", lambda *_a, o=option, v=max_var: setattr(o, "max_text", v.get()))
            self._min_vars.append(min_var)
            self._max_vars.append(max_var)

        self._render()
        self._place()
        self.window.deiconify()
        self.window.lift()
        self.window.focus_force()
        self._schedule_poll()

    def _detect_scale(self, parent) -> float:
        try:
            value = float(parent.winfo_fpixels("1i")) / 96.0
            if 0.75 <= value <= 4.0:
                return value
        except Exception:
            pass
        return 1.0

    def _screen_height(self) -> float:
        try:
            widget = getattr(self, "window", None) or self._parent
            return float(widget.winfo_screenheight()) / self._scale
        except Exception:
            return 700.0

    def _p(self, value: float) -> int:
        return max(1, int(round(float(value) * self._scale)))

    def _text_lines(self, text: str, width: int = TEXT_WRAP_CHARS) -> list[str]:
        lines = textwrap.wrap(str(text or ""), width=width, break_long_words=False, break_on_hyphens=False)
        return lines or [""]

    def _row_height(self, option: ModOption) -> float:
        lines = min(len(self._text_lines(option.text or "—")), ROW_MAX_LINES)
        meta_h = META_HEIGHT if self._meta_text(option) else 0.0
        return ROW_PY * 2 + lines * ROW_LINE_HEIGHT + meta_h

    def _layout_height(self) -> float:
        total = 0.0
        for option in self._options:
            total += self._row_height(option) + ROW_GAP
        if self._options:
            total -= ROW_GAP
        return total

    def _rows_geometry(self) -> list[tuple[float, float, ModOption]]:
        ys = []
        y = 0.0
        for option in self._options:
            h = self._row_height(option)
            ys.append((y, h, option))
            y += h + ROW_GAP
        return ys

    def _font_spec(self, size: float, weight: str = "normal", family: str = "Palatino Linotype"):
        return (family, -self._p(size), weight)

    def _text(self, x, y, text, family, size, fill, anchor="nw", weight="normal", width=None):
        options = {
            "text": str(text),
            "font": self._font_spec(size, weight, family),
            "fill": fill,
            "anchor": anchor,
            "tags": ("ui",),
        }
        if width:
            options["width"] = self._p(width)
        return self.canvas.create_text(self._p(x), self._p(y), **options)

    def _poly(self, x0, y0, x1, y1, cut, fill="", outline="", width=1.0):
        points = [
            (x0 + cut, y0),
            (x1 - cut, y0),
            (x1, y0 + cut),
            (x1, y1 - cut),
            (x1 - cut, y1),
            (x0 + cut, y1),
            (x0, y1 - cut),
            (x0, y0 + cut),
        ]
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
            self._p(x0), self._p(y0), self._p(x1), self._p(y1),
            fill=fill,
            width=max(1, self._p(width)),
            tags=("ui",),
        )

    def _region(self, x0, y0, x1, y1, callback):
        self._regions.append((x0, y0, x1, y1, callback))

    def _button(self, x0, y0, x1, y1, text, callback, primary=False, disabled=False):
        if primary:
            fill, outline, color = "#b8925a", C_GOLD_BRIGHT, "#16110a"
        else:
            fill, outline, color = C_DARK, C_GOLD if not disabled else C_CARD_LINE, FG_TEXT if not disabled else "#6b625a"
        self._poly(x0, y0, x1, y1, 4, fill=fill if not disabled else "#0c0f14", outline=outline, width=1.2)
        self._text(
            (x0 + x1) / 2.0,
            (y0 + y1) / 2.0,
            text,
            "Palatino Linotype",
            13.5,
            color,
            anchor="center",
            weight="bold" if primary else "normal",
        )
        if not disabled:
            self._region(x0, y0, x1, y1, callback)

    def _destroy_entries(self) -> None:
        for entry in self._entries:
            try:
                entry.destroy()
            except Exception:
                pass
        self._entries = []

    def _render(self) -> None:
        try:
            if not self.window.winfo_exists():
                return
        except Exception:
            return
        self._destroy_entries()
        self.canvas.delete("ui")
        self._regions = []
        self._draw_bg()
        self._draw_header()
        self._draw_rows()
        self._draw_footer()

    def _draw_bg(self) -> None:
        W = self._cw / self._scale
        H = self._h_logical
        self._poly(0.5, 0.5, W - 0.5, H - 0.5, 8, fill=BG_PANEL, outline="#ab8650", width=1.4)
        self._poly(4, 4, W - 4, H - 4, 6, fill="", outline="#54442a", width=1.0)
        c = 8
        for x0, y0, x1, y1 in (
            (c + 1, 1, 1, c + 1),
            (W - c - 1, 1, W - 1, c + 1),
            (c + 1, H - 1, 1, H - c - 1),
            (W - c - 1, H - 1, W - 1, H - c - 1),
        ):
            self._line(x0, y0, x1, y1, "#e8c684", 1.8)

    def _draw_header(self) -> None:
        W = self._cw / self._scale
        self._text(16, 19, _fit(self._title, 27), "Palatino Linotype", 15.5, NAME_FG, weight="bold")
        subtitle = self._subtitle or self._subtitle_placeholder()
        self._text(16, 52, _fit(subtitle, 31), "Palatino Linotype", 11, MUTED_FG)
        cx, cy, r = W - 28, 30, 6.0
        self._line(cx - r, cy - r, cx + r, cy + r, NAME_FG, 1.5)
        self._line(cx - r, cy + r, cx + r, cy - r, NAME_FG, 1.5)
        self._region(cx - 15, cy - 15, cx + 15, cy + 15, self.close)
        self._line(14, HEADER_H - 4, W - 14, HEADER_H - 4, C_SEP, 1.0)

    def _subtitle_placeholder(self) -> str:
        return "Прайс-чек модов" if self._language == "ru" else "Mod price check"

    def _draw_rows(self) -> None:
        W = self._cw / self._scale
        rows_top = HEADER_H + ROWS_TOP_PAD
        area_h = self._rows_area_h
        scroll = min(self._scroll, self._scroll_max)

        if not self._options:
            self._text(
                W / 2, rows_top + area_h / 2,
                ("Модов не найдено" if self._language == "ru" else "No mods found"),
                "Palatino Linotype", 13, MUTED_FG, anchor="center",
            )
            return

        bottom = scroll + area_h + 0.5
        for index, (top, height, option) in enumerate(self._rows_geometry()):
            if top + height < scroll:
                continue
            if top >= bottom:
                break
            y0 = rows_top + top - scroll
            y1 = y0 + height
            if y0 < rows_top - 0.5 or y1 > rows_top + area_h + 0.5:
                continue
            self._draw_row(y0, y1, option, index)

    def _field_positions(self, x1: float) -> dict:
        max_entry_x0 = x1 - FIELD_W
        max_label_right = max_entry_x0 - 3
        min_entry_x1 = max_label_right - FIELD_LABEL_W - FIELD_GAP
        min_entry_x0 = min_entry_x1 - FIELD_W
        min_label_right = min_entry_x0 - 3
        return {
            "min_label_right": min_label_right,
            "min_entry_x0": min_entry_x0,
            "max_label_right": max_label_right,
            "max_entry_x0": max_entry_x0,
        }

    def _draw_row(self, y0, y1, option: ModOption, index: int) -> None:
        W = self._cw / self._scale
        x0 = 14
        x1 = W - 14
        h = y1 - y0
        if h < 6:
            return
        matched = bool(option.matched)
        selected = bool(option.selected)
        ready = matched and selected
        fill = "#1b170f" if ready else ("#0d141a" if not matched else "#10161d")
        outline = "#6b5735" if ready else "#2a2214"
        self._poly(x0, y0, x1, y1, 4, fill=fill, outline=outline, width=1.1)

        check_r = 7.0
        check_x = x0 + 14
        check_y = y0 + ROW_PY + 10
        self._poly(check_x - check_r, check_y - check_r, check_x + check_r, check_y + check_r, 2.5,
                   fill=C_DARK, outline=(C_GOLD_BRIGHT if matched else "#4a3f28"), width=1.2)
        if ready:
            self._line(check_x - 2.4, check_y + 0.4, check_x - 0.6, check_y + 2.4, C_GOLD_BRIGHT, 1.6)
            self._line(check_x - 0.6, check_y + 2.4, check_x + 2.8, check_y - 2.4, C_GOLD_BRIGHT, 1.6)
        elif not matched:
            self._line(check_x - 2.4, check_y, check_x + 2.4, check_y, "#5a524a", 1.4)

        fields = self._field_positions(x1)
        text_x = check_x + 19
        wrap_chars = TEXT_WRAP_CHARS
        all_lines = self._text_lines(option.text or "—", wrap_chars)
        lines = all_lines[:ROW_MAX_LINES]
        if len(all_lines) > ROW_MAX_LINES:
            lines[-1] = lines[-1][: max(1, wrap_chars - 2)].rstrip() + "…"
        for line_index, line in enumerate(lines):
            self._text(
                text_x,
                y0 + ROW_PY + line_index * ROW_LINE_HEIGHT,
                line,
                "Palatino Linotype",
                12.5,
                FG_TEXT if matched else "#6b6155",
                anchor="nw",
            )
        meta = self._meta_text(option)
        if meta:
            meta_y = y0 + ROW_PY + len(lines) * ROW_LINE_HEIGHT
            self._text(text_x, meta_y, meta, "Palatino Linotype", 10.5, MUTED_FG)

        center_y = (y0 + y1) / 2.0
        label_min = "от" if self._language == "ru" else "from"
        label_max = "до" if self._language == "ru" else "to"
        self._text(fields["min_label_right"], center_y, label_min, "Palatino Linotype", 10.5, MUTED_FG, anchor="e")
        self._text(fields["max_label_right"], center_y, label_max, "Palatino Linotype", 10.5, MUTED_FG, anchor="e")
        self._make_entry(fields["min_entry_x0"], center_y, self._min_vars[index], matched)
        self._make_entry(fields["max_entry_x0"], center_y, self._max_vars[index], matched)

        callback = self._make_toggle(option)
        self._region(x0, y0, fields["min_label_right"] - 2, y1, callback)

    def _make_entry(self, x: float, center_y: float, variable, enabled: bool) -> None:
        entry = self._tk.Entry(
            self.canvas,
            textvariable=variable,
            font=self._font_spec(11.5),
            bg=C_DARK,
            fg=FG_TEXT,
            disabledbackground="#0b0f14",
            disabledforeground="#5d574d",
            insertbackground=FG_TEXT,
            justify="center",
            relief="flat",
            bd=0,
            highlightthickness=1,
            highlightbackground=C_CARD_LINE,
            highlightcolor=C_GOLD_BRIGHT,
        )
        if not enabled:
            entry.configure(state="disabled")
        self._entries.append(entry)
        self.canvas.create_window(
            self._p(x),
            self._p(center_y - FIELD_H / 2),
            anchor="nw",
            window=entry,
            width=self._p(FIELD_W),
            height=self._p(FIELD_H),
            tags=("ui",),
        )

    def _meta_text(self, option: ModOption) -> str:
        if not option.matched:
            return "не распознан" if self._language == "ru" else "unmatched"
        label = ""
        kind_label = _KIND_LABELS.get(option.kind)
        affix_label = _AFFIX_LABELS.get(option.affix)
        lang = "ru" if self._language == "ru" else "en"
        if affix_label:
            label = affix_label[0] if lang == "ru" else affix_label[1]
        elif kind_label and option.kind not in ("explicit", "implicit"):
            label = kind_label[0] if lang == "ru" else kind_label[1]
        tier = option.tier
        if tier:
            suffix = f" · ур. {tier}" if lang == "ru" else f" · T{tier}"
            label = (label + suffix) if label else suffix.lstrip(" ·")
        return label

    def _make_toggle(self, option: ModOption):
        def toggle():
            if not option.matched:
                return
            option.selected = not option.selected
            self._render()
        return toggle

    def _draw_footer(self) -> None:
        W = self._cw / self._scale
        H = self._h_logical
        rows_bottom = HEADER_H + ROWS_TOP_PAD + self._rows_area_h
        self._line(14, rows_bottom + 4, W - 14, rows_bottom + 4, C_SEP, 1.0)

        status_y = rows_bottom + 20
        price_line, info_line = self._result_lines()
        if price_line:
            self._text(16, status_y, _fit(price_line, 28), "Palatino Linotype", 16, NAME_FG, weight="bold")
        if info_line:
            self._text(16, status_y + 28, _fit(info_line, 35), "Palatino Linotype", 11, BODY_FG)

        self._draw_search_link(W, rows_bottom)

        button_y = H - 48
        button_h = 36
        self._button(W - 156, button_y, W - 16, button_y + button_h,
                     self._search_label(), self._start_search, True,
                     disabled=self._search_in_flight)

    def _search_label(self) -> str:
        if self._search_in_flight:
            return "…"
        return "Найти" if self._language == "ru" else "Search"

    def _draw_search_link(self, W, rows_bottom) -> None:
        result = self._result
        if result is None:
            return
        if not result.search_url or int(result.total or 0) <= 0:
            return
        label = "Открыть поиск" if self._language == "ru" else "Open search"
        self._text(W - 16, rows_bottom + 22, label, "Palatino Linotype", 11, C_GOLD_BRIGHT, anchor="ne", weight="bold")
        self._region(W - 141, rows_bottom + 10, W - 10, rows_bottom + 42,
                     lambda: self._open_search(result.search_url))

    def _result_lines(self) -> tuple[str, str]:
        result = self._result
        if self._search_in_flight:
            return (
                "Ищу цену…" if self._language == "ru" else "Checking price…",
                " ",
            )
        if result is None:
            return "", ""
        price_line = ""
        price_src = getattr(result, "price_div", None)
        if price_src is not None and price_src > 0:
            if self._price_text_fn is not None:
                price_line = self._price_text_fn(result) or ""
            if not price_line:
                price_line = default_price_text(result)
        if not price_line:
            price_line = self._error_text(result)
        if self._info_text_fn is not None:
            info_line = self._info_text_fn(result) or ""
        else:
            info_line = default_info_text(result, self._language)
        return price_line, info_line

    def _error_text(self, result) -> str:
        lang = self._language
        err = str(getattr(result, "error", "") or "")
        if err == "no_clipboard":
            return "Не удалось скопировать предмет" if lang == "ru" else "Could not copy the item"
        if err == "not_item":
            return "В буфере не текст предмета" if lang == "ru" else "Not an item in clipboard"
        if err in ("unresolved_item", "not_found") or int(getattr(result, "total", 0) or 0) == 0:
            return "Цена не найдена" if lang == "ru" else "Price not found"
        return "Не удалось проверить цену" if lang == "ru" else "Price check failed"

    def _open_search(self, url: str) -> None:
        try:
            if self._on_open_url is not None:
                self._on_open_url(url)
        except Exception:
            pass

    def _start_search(self) -> None:
        if self._search_in_flight:
            return
        self._search_in_flight = True
        self._result = None
        self._render()
        self._sync_listing(rows=[], status="", searching=True)
        try:
            if self._on_search is not None:
                self._on_search(selected_filters(self._options))
        except Exception:
            self._search_in_flight = False
            self._render()

    def _apply_result(self, result) -> None:
        self._result = result
        self._search_in_flight = False
        try:
            self._render()
        except Exception:
            pass
        rows = list(getattr(result, "listings", []) or [])
        status = ""
        if not rows:
            status = self._error_text(result)
        self._sync_listing(rows=rows, status=status, searching=False)

    def post_result(self, result) -> None:
        try:
            self._queue.put(result)
        except Exception:
            pass

    def _listing_closed(self) -> None:
        self._listing = None
        self._listing_offset = None

    def _sync_listing(self, rows=None, status: str = "", searching: bool = False) -> None:
        if self._closed:
            return
        if self._listing is None or not self._listing.is_open():
            self._listing_offset = None
            try:
                self._listing = ListingWindow(
                    self._parent,
                    language=self._language,
                    on_close=self._listing_closed,
                    on_move=self._listing_moved,
                )
            except Exception:
                self._listing = None
                return
        try:
            self._listing.update_content(rows=rows, status=status, searching=searching)
            self._place_listing()
            self._listing.show()
        except Exception:
            pass

    def _initial_listing_geometry(self, mx: int, my: int, listing) -> tuple[int, int] | None:
        try:
            mw = self.window.winfo_width()
            lw = listing.width_px()
            lh = listing.height_px()
            from pricelens.screen import monitor_rect_for_point

            mon_left, mon_top, mon_w, mon_h = monitor_rect_for_point(mx, my)
            x = mx - lw - 8
            if x < mon_left:
                x = mx + mw + 8
                if x + lw > mon_left + mon_w:
                    x = max(mon_left, mon_left + mon_w - lw)
            y = max(mon_top, min(my, mon_top + mon_h - lh))
            return int(x), int(y)
        except Exception:
            try:
                return int(max(0, mx - listing.width_px() - 8)), int(my)
            except Exception:
                return None

    def _place_listing(self) -> None:
        listing = self._listing
        if listing is None:
            return
        try:
            self.window.update_idletasks()
            mx = self.window.winfo_rootx()
            my = self.window.winfo_rooty()
        except Exception:
            return
        if self._listing_offset is None:
            geometry = self._initial_listing_geometry(mx, my, listing)
            if geometry is None:
                return
            self._listing_offset = (geometry[0] - mx, geometry[1] - my)
            listing.set_geometry(*geometry)
        else:
            dx, dy = self._listing_offset
            listing.set_geometry(mx + dx, my + dy)

    def _listing_moved(self, x: int, y: int) -> None:
        if self._closed or self._listing_offset is None:
            return
        dx, dy = self._listing_offset
        try:
            self.window.geometry(f"+{int(x) - dx}+{int(y) - dy}")
        except Exception:
            pass

    def _schedule_poll(self) -> None:
        try:
            self._poll_job = self.window.after(60, self._poll)
        except Exception:
            self._poll_job = None

    def _poll(self) -> None:
        self._poll_job = None
        if self._closed:
            return
        try:
            while True:
                self._apply_result(self._queue.get_nowait())
        except queue.Empty:
            pass
        except Exception:
            pass
        if not self._closed:
            self._check_outside_click()
        if not self._closed:
            self._schedule_poll()

    def _contains_screen_point(self, x: int, y: int) -> bool:
        if _point_in_window(self.window, x, y):
            return True
        listing = self._listing
        if listing is not None and listing.is_open():
            if listing.contains_screen_point(x, y):
                return True
        return False

    def _check_outside_click(self) -> None:
        pressed = _left_button_pressed()
        was_down = self._click_was_down
        self._click_was_down = pressed
        if not pressed or was_down:
            return
        pos = _cursor_screen_pos()
        if pos is None:
            return
        if self._contains_screen_point(pos[0], pos[1]):
            return
        self.close()

    def _place(self) -> None:
        try:
            from pricelens.overlay import compute_cursor_position
            from pricelens.screen import cursor_pos, monitor_rect_for_point

            cursor = self._cursor or cursor_pos()
            screen = monitor_rect_for_point(cursor[0], cursor[1])
            size = (self._cw, self._ch)
            try:
                x, y = compute_cursor_position(cursor, size, screen, (18, 20))
            except Exception:
                x = screen[0] + max(0, (screen[2] - self._cw) // 2)
                y = screen[1] + max(0, (screen[3] - self._ch) // 2)
            self.window.geometry(f"{self._cw}x{self._ch}+{x}+{y}")
        except Exception:
            try:
                self.window.geometry(f"{self._cw}x{self._ch}+100+100")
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
        if event.y < self._p(HEADER_H + 6):
            try:
                self._drag = (event.x_root - self.window.winfo_rootx(), event.y_root - self.window.winfo_rooty())
            except Exception:
                self._drag = None

    def _on_drag(self, event) -> None:
        if self._drag is None:
            return
        dx, dy = self._drag
        nx = int(event.x_root - dx)
        ny = int(event.y_root - dy)
        try:
            self.window.geometry(f"+{nx}+{ny}")
        except Exception:
            pass
        listing = self._listing
        if listing is not None and self._listing_offset is not None:
            ldx, ldy = self._listing_offset
            try:
                if listing.is_open():
                    listing.set_geometry(nx + ldx, ny + ldy)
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
        if over != self._hover_region:
            self._hover_region = over
            try:
                self.canvas.configure(cursor="hand2" if over else "")
            except Exception:
                pass

    def _on_wheel(self, event) -> str:
        if self._scroll_max <= 0:
            return "break"
        delta = int(getattr(event, "delta", 0) or 0)
        if not delta:
            delta = int(getattr(event, "num", 0) or 0) * 3
        amount = 48 * (1 if delta < 0 else -1)
        self._scroll = max(0.0, min(self._scroll_max, self._scroll + amount))
        self._render()
        return "break"

    def _on_key(self, event) -> str:
        key = getattr(event, "keysym", "")
        if key == "Escape":
            self.close()
            return "break"
        if key in ("Return", "KP_Enter"):
            self._start_search()
            return "break"
        return ""

    def focus(self) -> None:
        try:
            self.window.deiconify()
            self.window.lift()
            self.window.focus_force()
        except Exception:
            pass

    def is_open(self) -> bool:
        if self._closed:
            return False
        try:
            return bool(self.window.winfo_exists())
        except Exception:
            return False

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._destroy_entries()
        if self._poll_job is not None:
            try:
                self.window.after_cancel(self._poll_job)
            except Exception:
                pass
            self._poll_job = None
        listing = self._listing
        self._listing = None
        if listing is not None:
            try:
                listing.close()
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
