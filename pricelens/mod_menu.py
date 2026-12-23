from __future__ import annotations

import math
import queue
import sys
import textwrap
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from pricelens.item_text import Item
from pricelens.mod_stats import ModStats

BG_KEY = "#010203"
BG_PANEL = "#12141c"
FONT_FAMILY = "Segoe UI"
FONT_FAMILY_SEMIBOLD = "Segoe UI Semibold"
FG_TEXT = "#eef2f7"
NAME_FG = "#f0d39a"
MUTED_FG = "#aaa598"
BODY_FG = "#d7d1c4"
C_GOLD = "#ab8650"
C_GOLD_BRIGHT = "#e8c684"
C_CARD = "#1b170f"
C_CARD_LINE = "#3d3220"
C_DARK = "#080d12"
C_SEP = "#2a2214"

PANEL_W = 500
HEADER_H = 78
META_H = 58
TABLE_HEAD_H = 24
ROWS_TOP_PAD = 4
ROWS_TOP = HEADER_H + META_H + TABLE_HEAD_H + ROWS_TOP_PAD
DPS_ROW_H = 46
DPS_FIELDS = (("dps", 14), ("pdps", 130), ("edps", 246))
FOOTER_H = 74
ROW_GAP = 0
ROW_LINE_HEIGHT = 19
ROW_PY = 8
ROW_MAX_LINES = 2
META_HEIGHT = 15
TEXT_WRAP_CHARS = 36
MAX_ROWS_AREA_FRAC = 0.74
FIELD_W = 48
FIELD_H = 27
FIELD_GAP = 0
FIELD_LABEL_W = 0

LISTING_W = 472
LISTING_HEADER_H = 74
LISTING_ROW_H = 27
LISTING_BOTTOM_PAD = 10
LISTING_MAX_ROWS = 15
LISTING_EMPTY_H = 42
LISTING_FOOTER_H = 66
AUTO_SEARCH_DELAY_MS = 600
AUTO_SEARCH_RETRY_MS = 150

_MATCH_KINDS = ("implicit", "enchant", "fractured", "desecrated", "rune")

_KIND_LABELS = {
    "explicit": ("явный", "explicit"),
    "implicit": ("неявный", "implicit"),
    "enchant": ("зачарование", "enchant"),
    "fractured": ("расколотый", "fractured"),
    "desecrated": ("очернённый", "desecrated"),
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


def discounted_number(value) -> float | None:
    """Снимает 10% со значения мода с округлением результата в большую сторону."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    reduced = number * 9 / 10
    if number.is_integer():
        return math.ceil(reduced)
    return math.ceil(round(reduced, 9) * 100) / 100


def initial_dps_text(value) -> str:
    """Начальное значение поля ДПС: на 10% меньше с округлением вверх до десятых."""
    adjusted = discounted_number(value)
    if adjusted is None:
        return ""
    return f"{math.ceil(round(adjusted * 10, 9)) / 10:.1f}"


@dataclass
class ModStat:
    text: str
    raw: str = ""
    kind: str = "explicit"
    stat_id: str = ""
    stat_ids: list[str] = field(default_factory=list)
    matched: bool = False
    value: float | None = None
    better: int = 1
    placeholders: int = 1
    min_text: str = ""
    max_text: str = ""
    fractured_stat_id: str = ""
    selected: bool = False


@dataclass
class ModOption:
    stats: list[ModStat] = field(default_factory=list)
    kind: str = "explicit"
    affix: str = ""
    tier: int | None = None
    selected: bool = False
    fractured: bool = False

    @property
    def text(self) -> str:
        return self.stats[0].text if self.stats else ""

    @property
    def raw(self) -> str:
        return self.stats[0].raw if self.stats else ""

    @property
    def matched(self) -> bool:
        return any(stat.matched for stat in self.stats)

    @property
    def stat_id(self) -> str:
        for stat in self.stats:
            if stat.stat_id:
                return stat.stat_id
        return ""

    @property
    def value(self) -> float | None:
        return self.stats[0].value if self.stats else None

    @property
    def better(self) -> int:
        return self.stats[0].better if self.stats else 1

    @property
    def placeholders(self) -> int:
        return self.stats[0].placeholders if self.stats else 1

    @property
    def min_text(self) -> str:
        return self.stats[0].min_text if self.stats else ""

    @min_text.setter
    def min_text(self, value: str) -> None:
        if self.stats:
            self.stats[0].min_text = str(value or "")

    @property
    def max_text(self) -> str:
        return self.stats[0].max_text if self.stats else ""

    @max_text.setter
    def max_text(self, value: str) -> None:
        if self.stats:
            self.stats[0].max_text = str(value or "")

    @property
    def fractured_stat_id(self) -> str:
        for stat in self.stats:
            if stat.fractured_stat_id:
                return stat.fractured_stat_id
        return ""


def _build_stat_option(text: str, raw: str, values, kind: str, match, fractured_match) -> ModStat:
    value = values[0] if values else None
    better = match.better if match else 1
    placeholders = match.placeholders if match else 1
    min_text = ""
    max_text = ""
    if match and value is not None and placeholders == 1 and better != 0:
        adjusted = discounted_number(value)
        if adjusted is not None:
            if better < 0:
                max_text = format_number(adjusted)
            else:
                min_text = format_number(adjusted)
    all_ids: list[str] = []
    if match:
        source_ids = match.all_stat_ids() if hasattr(match, "all_stat_ids") else ()
        for stat_id in source_ids or (match.stat_id,):
            if stat_id and stat_id not in all_ids:
                all_ids.append(stat_id)
    return ModStat(
        text=text,
        raw=raw,
        kind=kind,
        stat_id=match.stat_id if match else "",
        stat_ids=all_ids,
        matched=bool(match),
        value=value,
        better=better,
        placeholders=placeholders,
        min_text=min_text,
        max_text=max_text,
        fractured_stat_id=fractured_match.stat_id if fractured_match else "",
        selected=bool(match),
    )


def build_mod_options(item: Item | None, mod_stats: ModStats | None, language: str = "ru") -> list[ModOption]:
    if item is None:
        return []
    lang = _lang_code(language)
    stats = mod_stats or ModStats()
    weapon = bool(item.is_weapon)
    options: list[ModOption] = []
    for mod in item.mods:
        mod_kind = mod.kind if mod.kind in _MATCH_KINDS else "explicit"
        stat_options: list[ModStat] = []
        for line in mod.stat_lines():
            kind = line.kind if line.kind in _MATCH_KINDS else mod_kind
            match = stats.match(line.text, lang, kind, weapon=weapon)
            if match is None and line.raw:
                match = stats.match(line.raw, lang, kind, weapon=weapon)
            fractured_match = stats.match_kind(line.text, lang, "fractured", weapon=weapon)
            if fractured_match is None and line.raw:
                fractured_match = stats.match_kind(line.raw, lang, "fractured", weapon=weapon)
            stat_options.append(_build_stat_option(line.text, line.raw, line.values, kind, match, fractured_match))
        matched = any(stat.matched for stat in stat_options)
        options.append(
            ModOption(
                stats=stat_options,
                kind=mod.kind,
                affix=mod.affix,
                tier=mod.tier,
                selected=matched,
                fractured=mod.kind == "fractured",
            )
        )
    return options


def selected_stat_ids(options) -> set[str]:
    ids = set()
    for option in options or []:
        if option.matched and option.selected:
            for stat in option.stats:
                if not (stat.matched and stat.selected):
                    continue
                stat_ids = stat.stat_ids or ([stat.stat_id] if stat.stat_id else [])
                ids.update(stat_id for stat_id in stat_ids if stat_id)
    return ids


def _stat_search_ids(stat: ModStat, fractured: bool) -> list[str]:
    if fractured and stat.fractured_stat_id:
        return [stat.fractured_stat_id]
    ids: list[str] = []
    for stat_id in list(stat.stat_ids or []) + [stat.stat_id]:
        if stat_id and stat_id not in ids:
            ids.append(stat_id)
    return ids


def selected_filters(options) -> list[dict]:
    groups: dict[tuple[str, ...], dict] = {}
    seen_unmatched: set[str] = set()
    for option in options or []:
        if option.matched and option.selected:
            fractured = bool(getattr(option, "fractured", False))
            for stat in option.stats:
                if not (stat.matched and stat.selected):
                    continue
                stat_ids = _stat_search_ids(stat, fractured)
                if not stat_ids:
                    continue
                key = tuple(stat_ids)
                low = parse_number(stat.min_text)
                high = parse_number(stat.max_text)
                existing = groups.get(key)
                if existing is None:
                    groups[key] = {
                        "stat_id": stat_ids[0],
                        "stat_ids": stat_ids,
                        "min": low,
                        "max": high,
                    }
                else:
                    if low is not None:
                        existing["min"] = low if existing["min"] is None else max(existing["min"], low)
                    if high is not None:
                        existing["max"] = high if existing["max"] is None else min(existing["max"], high)
        elif not option.matched:
            for stat in option.stats:
                if stat.text in seen_unmatched:
                    continue
                seen_unmatched.add(stat.text)
                groups[("", stat.text)] = {
                    "stat_id": "",
                    "unmatched": True,
                    "text": stat.text,
                    "min": parse_number(stat.min_text),
                    "max": parse_number(stat.max_text),
                }
    return list(groups.values())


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


def _draw_checkbox(owner, check_x: float, check_y: float, checked: bool, clickable: bool) -> None:
    check_r = 7.0
    owner._poly(
        check_x - check_r, check_y - check_r, check_x + check_r, check_y + check_r, 2.5,
        fill=C_DARK, outline=(C_GOLD_BRIGHT if clickable else "#4a3f28"), width=1.2,
    )
    if checked:
        owner._line(check_x - 2.4, check_y + 0.4, check_x - 0.6, check_y + 2.4, C_GOLD_BRIGHT, 1.6)
        owner._line(check_x - 0.6, check_y + 2.4, check_x + 2.8, check_y - 2.4, C_GOLD_BRIGHT, 1.6)
    elif not clickable:
        owner._line(check_x - 2.4, check_y, check_x + 2.4, check_y, "#5a524a", 1.4)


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
    def __init__(self, parent, language: str = "ru", on_close=None, on_move=None, on_open_search=None, on_search=None) -> None:
        import tkinter as tk

        self._tk = tk
        self._parent = parent
        self._language = _lang_code(language)
        self._on_close = on_close
        self._on_move = on_move
        self._on_open_search = on_open_search
        self._on_search = on_search
        self._search_url = ""
        self._info_line = ""
        self._button_rect = None
        self._search_rect = None
        self._scale = self._detect_scale(parent)
        self._cw = max(1, int(round(LISTING_W * self._scale)))
        self._currency_cache: dict[str, str] = {}
        self._icon_cache: dict[str, object] = {}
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
            return LISTING_HEADER_H + count * LISTING_ROW_H + LISTING_BOTTOM_PAD + LISTING_FOOTER_H
        return LISTING_HEADER_H + LISTING_EMPTY_H + LISTING_BOTTOM_PAD + LISTING_FOOTER_H

    def width_px(self) -> int:
        return self._cw

    def height_px(self) -> int:
        return self._ch

    def update_content(
        self,
        rows=None,
        status: str = "",
        searching: bool = False,
        search_url: str | None = None,
        info_line: str = "",
    ) -> None:
        if rows is not None:
            self._rows = [row for row in rows if isinstance(row, dict)]
            self._hover_row = None
            self._hide_preview()
        self._status = str(status or "")
        self._searching = bool(searching)
        self._info_line = str(info_line or "")
        if search_url is not None:
            self._search_url = str(search_url or "") if not self._searching else ""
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

    def _font_spec(self, size: float, weight: str = "normal", family: str = FONT_FAMILY):
        if weight == "semibold":
            family, weight = FONT_FAMILY_SEMIBOLD, "normal"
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
        self._button_rect = None
        W = self._cw / self._scale
        H = self._ch / self._scale
        self._poly(0.5, 0.5, W - 0.5, H - 0.5, 8, fill=BG_PANEL, outline="#ab8650", width=1.4)
        self._poly(4, 4, W - 4, H - 4, 6, fill="", outline="#54442a", width=1.0)

        title = "Найденные предметы" if self._language == "ru" else "Listings"
        self._text(16, 12, title, FONT_FAMILY, 14, NAME_FG, weight="bold")
        cx, cy, r = W - 26, 26, 5.5
        self._line(cx - r, cy - r, cx + r, cy + r, NAME_FG, 1.4)
        self._line(cx - r, cy + r, cx + r, cy - r, NAME_FG, 1.4)
        self._close_rect = (cx - 12, cy - 12, cx + 12, cy + 12)

        header_labels = self._column_headers()
        for (key, x, width), label in zip(LISTING_COLUMNS, header_labels):
            self._text(x, 41, label, FONT_FAMILY, 10.5, MUTED_FG, weight="semibold")
        self._line(14, 62, W - 14, 62, C_SEP, 1.0)

        if self._searching and not self._rows:
            self._text(W / 2, LISTING_HEADER_H + LISTING_EMPTY_H / 2,
                       "Ищу похожие предметы…" if self._language == "ru" else "Searching similar items…",
                       FONT_FAMILY, 12.5, BODY_FG, anchor="center")
        elif not self._rows:
            status = self._status or ("Ничего не найдено" if self._language == "ru" else "No listings found")
            self._text(W / 2, LISTING_HEADER_H + LISTING_EMPTY_H / 2,
                       status, FONT_FAMILY, 12.5, MUTED_FG, anchor="center")
        else:
            y = LISTING_HEADER_H
            for index, row in enumerate(self._rows[:LISTING_MAX_ROWS]):
                if index == self._hover_row:
                    self._poly(8, y, W - 8, y + LISTING_ROW_H - 2, 3, fill="#1b170f", outline="#5c4b2f", width=1.0)
                elif index % 2 == 1:
                    self._poly(8, y, W - 8, y + LISTING_ROW_H - 2, 3, fill="#0f151c")
                values = self._row_values(row)
                row_currency = str(row.get("currency") or "")
                for (key, x, width), value in zip(LISTING_COLUMNS, values):
                    weight = "semibold" if key == "price" else "normal"
                    text_x = x
                    if key == "price":
                        icon = self._currency_icon(row_currency) if row_currency else None
                        if icon is not None:
                            self.canvas.create_image(
                                self._p(x), self._p(y + LISTING_ROW_H / 2 - 1),
                                anchor="w", image=icon, tags=("ui",),
                            )
                            text_x = x + 19
                    self._text(
                        text_x, y + LISTING_ROW_H / 2 - 1, value, FONT_FAMILY, 11.5, FG_TEXT,
                        anchor="w", weight=weight,
                    )
                y += LISTING_ROW_H
            hint = "Shift — предмет" if self._language == "ru" else "Shift — item"
            hint_color = C_GOLD_BRIGHT if self._hover_row is not None else MUTED_FG
            self._text(W - 44, 17, hint, FONT_FAMILY, 10.5, hint_color, anchor="e", weight="semibold")

        self._draw_footer(W, H)

    def _draw_footer(self, W: float, H: float) -> None:
        self._button_rect = None
        self._search_rect = None
        footer_top = H - LISTING_FOOTER_H
        self._line(14, footer_top, W - 14, footer_top, C_SEP, 1.0)
        if self._info_line:
            self._text(16, footer_top + 12, _fit(self._info_line, 34), FONT_FAMILY, 11.5, BODY_FG)

        by1 = H - 10
        by0 = by1 - 28
        by_mid = (by0 + by1) / 2.0

        sx1 = W - 14
        sx0 = sx1 - 88
        search_disabled = self._searching or self._on_search is None
        search_fill = "#0c0f14" if search_disabled else "#b8925a"
        search_outline = C_CARD_LINE if search_disabled else C_GOLD_BRIGHT
        search_color = "#6b625a" if search_disabled else "#16110a"
        self._poly(sx0, by0, sx1, by1, 4, fill=search_fill, outline=search_outline, width=1.2)
        search_label = "Найти" if self._language == "ru" else "Search"
        self._text(
            (sx0 + sx1) / 2.0, by_mid, search_label,
            FONT_FAMILY, 12.5, search_color, anchor="center", weight="semibold",
        )
        if not search_disabled:
            self._search_rect = (sx0, by0, sx1, by1)

        bx1 = sx0 - 8
        bx0 = bx1 - 126
        disabled = not self._search_url or self._searching
        fill = "#0c0f14" if disabled else C_DARK
        outline = C_CARD_LINE if disabled else C_GOLD
        color = "#6b625a" if disabled else FG_TEXT
        self._poly(bx0, by0, bx1, by1, 4, fill=fill, outline=outline, width=1.2)
        label = "Открыть сайт" if self._language == "ru" else "Open site"
        self._text(
            (bx0 + bx1) / 2.0, by_mid, label,
            FONT_FAMILY, 12.5, color, anchor="center",
        )
        if not disabled:
            self._button_rect = (bx0, by0, bx1, by1)

    def _request_search(self) -> None:
        if self._searching or self._on_search is None:
            return
        self._on_search()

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

    def _currency_icon(self, currency: str):
        key = str(currency or "").strip().lower()
        if not key:
            return None
        if key in self._icon_cache:
            return self._icon_cache[key]
        icon = None
        try:
            from PIL import Image, ImageTk

            candidates: list[Path] = []
            if getattr(sys, "frozen", False):
                exe_dir = Path(sys.executable).resolve().parent
                candidates.extend([exe_dir / "cache" / "icons", exe_dir.parent / "cache" / "icons"])
            candidates.append(Path(__file__).resolve().parent.parent / "cache" / "icons")
            icon_path = next((folder / f"{key}.webp" for folder in candidates if (folder / f"{key}.webp").exists()), None)
            if icon_path is not None:
                size = max(12, int(round(16 * self._scale)))
                with Image.open(icon_path) as img:
                    resized = img.convert("RGBA").resize((size, size), Image.LANCZOS)
                    icon = ImageTk.PhotoImage(resized, master=self.window)
        except Exception:
            icon = None
        self._icon_cache[key] = icon
        return icon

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
        if self._button_rect is not None:
            x0, y0, x1, y1 = self._button_rect
            if x0 <= lx <= x1 and y0 <= ly <= y1:
                self._open_site()
                return
        if self._search_rect is not None:
            x0, y0, x1, y1 = self._search_rect
            if x0 <= lx <= x1 and y0 <= ly <= y1:
                self._request_search()
                return
        if ly < 42:
            try:
                self._drag = (event.x_root - self.window.winfo_rootx(), event.y_root - self.window.winfo_rooty())
            except Exception:
                self._drag = None

    def _open_site(self) -> None:
        if self._searching or not self._search_url:
            return
        if self._on_open_search is not None:
            try:
                self._on_open_search()
            except Exception:
                pass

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
_PREVIEW_LINE_H = 19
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
        if weight == "semibold":
            return (FONT_FAMILY_SEMIBOLD, -self._p(size), "normal")
        return (FONT_FAMILY, -self._p(size), weight)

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
            explicit_color = BODY_FG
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
                color = "#c25d38" if "Оскверн" in text else MUTED_FG
            else:
                color = explicit_color
            lines.append((_fit(text, 36), color))
        if not lines:
            lines.append(("Без модов" if self._language == "ru" else "No mods", MUTED_FG))
        if len(lines) > _PREVIEW_MAX_LINES:
            lines = lines[:_PREVIEW_MAX_LINES - 1] + [("…", MUTED_FG)]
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
        self._text_extent(14, 12, _fit(name, 32), 14, name_color, "bold")
        base = str(data.get("base") or "")
        if base and base != name:
            self._text_extent(14, 37, _fit(base, 38), 11, name_color)
        self._line(10, _PREVIEW_HEADER_H - 8, W - 10, _PREVIEW_HEADER_H - 8, "#2a2214", 1.0)

        y = _PREVIEW_HEADER_H
        for text, color in lines:
            self._text_extent(14, y, text, 11, color)
            y += _PREVIEW_LINE_H

        price, time_text, seller = self._footer_parts(data)
        footer_y = H - _PREVIEW_FOOTER_H + 9
        self._line(10, H - _PREVIEW_FOOTER_H, W - 10, H - _PREVIEW_FOOTER_H, "#2a2214", 1.0)
        parts = [part for part in (price, time_text, seller) if part]
        footer = "  ·  ".join(parts)
        self._text_extent(14, footer_y, _fit(footer, 48), 10.5, BODY_FG)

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
        item_meta=None,
        auto_search: bool = False,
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
        self._auto_search_on_open = bool(auto_search)

        self._queue: queue.Queue = queue.Queue()
        self._result = None
        self._search_in_flight = False
        self._auto_job = None
        self._auto_pending = False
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
        meta = dict(item_meta or {})
        rarity = str(meta.get("rarity") or "rare").lower()
        if rarity not in ("normal", "magic", "rare", "unique"):
            rarity = "rare"
        self._meta = {
            "level": str(meta.get("level") or ""),
            "rarity": rarity,
            "corrupted": bool(meta.get("corrupted")),
            "base": bool(meta.get("base", True)),
        }
        weapon = meta.get("weapon") if isinstance(meta.get("weapon"), dict) else {}
        self._weapon = {
            key: weapon.get(key)
            for key in ("dps", "pdps", "edps")
            if weapon.get(key) is not None
        }
        self._has_weapon = bool(self._weapon)
        self._rows_top = ROWS_TOP + (DPS_ROW_H if self._has_weapon else 0)

        self._scale = self._detect_scale(parent)
        self._cw = max(1, int(round(PANEL_W * self._scale)))

        self._content_h = self._layout_height()
        screen_h = self._screen_height()
        max_h_logical = max(160.0, screen_h * MAX_ROWS_AREA_FRAC)
        available_h = screen_h - 70.0 - self._rows_top
        if available_h > 120.0:
            max_h_logical = min(max_h_logical, available_h)
        rows_area_h = min(self._content_h, max_h_logical)
        self._rows_area_h = max(0.0, rows_area_h)
        self._scroll_max = max(0.0, self._content_h - self._rows_area_h)
        self._h_logical = self._rows_top + self._rows_area_h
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
            option_min_vars = []
            option_max_vars = []
            for stat in option.stats:
                min_var = tk.StringVar(master=self.window, value=stat.min_text)
                max_var = tk.StringVar(master=self.window, value=stat.max_text)
                min_var.trace_add(
                    "write",
                    lambda *_a, s=stat, v=min_var: (setattr(s, "min_text", v.get()), self._schedule_auto_search()),
                )
                max_var.trace_add(
                    "write",
                    lambda *_a, s=stat, v=max_var: (setattr(s, "max_text", v.get()), self._schedule_auto_search()),
                )
                option_min_vars.append(min_var)
                option_max_vars.append(max_var)
            self._min_vars.append(option_min_vars)
            self._max_vars.append(option_max_vars)
        self._level_var = tk.StringVar(master=self.window, value=self._meta["level"])
        self._level_var.trace_add(
            "write",
            lambda *_a, v=self._level_var: (self._meta.__setitem__("level", v.get()), self._schedule_auto_search()),
        )
        self._dps_vars: dict = {}
        for key, _x in DPS_FIELDS:
            if key not in self._weapon:
                continue
            initial = initial_dps_text(self._weapon[key])
            var = tk.StringVar(master=self.window, value=initial)
            var.trace_add("write", lambda *_a: self._schedule_auto_search())
            self._dps_vars[key] = var

        self._render()
        self._place()
        self.window.deiconify()
        self.window.lift()
        self.window.focus_force()
        self._schedule_poll()
        if self._auto_search_on_open and self._on_search is not None:
            self._auto_search_on_open = False
            self._schedule_auto_search(0)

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

    def _stat_lines(self, stat: ModStat) -> list[str]:
        wrap_chars = TEXT_WRAP_CHARS
        all_lines = self._text_lines(stat.text or "—", wrap_chars)
        lines = all_lines[:ROW_MAX_LINES]
        if len(all_lines) > ROW_MAX_LINES:
            lines[-1] = lines[-1][: max(1, wrap_chars - 2)].rstrip() + "…"
        return lines

    def _stat_block_height(self, stat: ModStat) -> float:
        return max(len(self._stat_lines(stat)) * ROW_LINE_HEIGHT, FIELD_H + 2)

    def _row_height(self, option: ModOption) -> float:
        stats_h = sum(self._stat_block_height(stat) for stat in option.stats)
        meta_h = META_HEIGHT if self._meta_text(option) else 0.0
        return ROW_PY * 2 + stats_h + meta_h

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

    def _font_spec(self, size: float, weight: str = "normal", family: str = FONT_FAMILY):
        if weight == "semibold":
            family, weight = FONT_FAMILY_SEMIBOLD, "normal"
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
            FONT_FAMILY,
            13.5,
            color,
            anchor="center",
            weight="semibold" if primary else "normal",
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
        self._draw_meta()
        self._draw_rows()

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
        self._text(16, 15, _fit(self._title, 40), FONT_FAMILY, 15.5, NAME_FG, weight="bold")
        subtitle = self._subtitle or self._subtitle_placeholder()
        self._text(16, 43, _fit(subtitle, 52), FONT_FAMILY, 11.5, MUTED_FG)
        cx, cy, r = W - 28, 27, 6.0
        self._line(cx - r, cy - r, cx + r, cy + r, NAME_FG, 1.5)
        self._line(cx - r, cy + r, cx + r, cy - r, NAME_FG, 1.5)
        self._region(cx - 15, cy - 15, cx + 15, cy + 15, self.close)
        self._line(14, HEADER_H - 4, W - 14, HEADER_H - 4, C_SEP, 1.0)

    def _rarity_label(self) -> str:
        labels = {
            "normal": ("Обычный", "Normal"),
            "magic": ("Волшебный", "Magic"),
            "rare": ("Редкий", "Rare"),
            "unique": ("Уникальный", "Unique"),
        }
        pair = labels.get(self._meta["rarity"], labels["rare"])
        return pair[0] if self._language == "ru" else pair[1]

    def _cycle_rarity(self) -> None:
        order = ("normal", "magic", "rare", "unique")
        index = order.index(self._meta["rarity"]) if self._meta["rarity"] in order else 2
        self._meta["rarity"] = order[(index + 1) % len(order)]
        self._render()
        self._schedule_auto_search()

    def _toggle_corrupted(self) -> None:
        self._meta["corrupted"] = not bool(self._meta["corrupted"])
        self._render()
        self._schedule_auto_search()

    def _toggle_base(self) -> None:
        self._meta["base"] = not bool(self._meta.get("base", True))
        self._render()
        self._schedule_auto_search()

    def _make_meta_entry(self, x: float, y: float, variable) -> None:
        entry = self._tk.Entry(
            self.canvas,
            textvariable=variable,
            font=self._font_spec(12.5, "semibold"),
            bg=C_DARK,
            fg=FG_TEXT,
            insertbackground=FG_TEXT,
            relief="flat",
            bd=0,
            justify="center",
            highlightthickness=1,
            highlightbackground=C_CARD_LINE,
            highlightcolor=C_GOLD_BRIGHT,
        )
        self._entries.append(entry)
        self.canvas.create_window(
            self._p(x), self._p(y), anchor="nw", window=entry,
            width=self._p(104), height=self._p(28), tags=("ui",),
        )

    def _draw_meta(self) -> None:
        W = self._cw / self._scale
        y0 = HEADER_H
        label_y = y0 + 9
        field_y = y0 + 20
        ru = self._language == "ru"
        self._text(14, label_y, "Уровень" if ru else "Level", FONT_FAMILY, 10, MUTED_FG)
        self._make_meta_entry(14, field_y, self._level_var)
        self._text(130, label_y, "Редкость" if ru else "Rarity", FONT_FAMILY, 10, MUTED_FG)
        rar_x, rar_w, rar_h = 130, 150, 28
        self._poly(rar_x, field_y, rar_x + rar_w, field_y + rar_h, 3, fill=C_DARK, outline=C_CARD_LINE, width=1.1)
        self._text(rar_x + 8, field_y + rar_h / 2, self._rarity_label(), FONT_FAMILY, 12, FG_TEXT, anchor="w")
        self._text(rar_x + rar_w - 9, field_y + rar_h / 2, "▾", FONT_FAMILY, 11, MUTED_FG, anchor="e")
        self._region(rar_x, field_y, rar_x + rar_w, field_y + rar_h, self._cycle_rarity)
        self._text(292, label_y, "Осквернён" if ru else "Corrupted", FONT_FAMILY, 10, MUTED_FG)
        bx, by, bw, bh = 292, field_y, 104, 28
        on = bool(self._meta["corrupted"])
        self._poly(bx, by, bx + bw, by + bh, 3, fill="#33260f" if on else C_DARK,
                   outline=C_GOLD_BRIGHT if on else C_CARD_LINE, width=1.1)
        tx, ty = bx + 8, by + 7
        self._poly(tx, ty, tx + 24, ty + 14, 6, fill="#3a2d17" if on else "#0b0f14",
                   outline=C_GOLD if on else "#4a3f28", width=1.0)
        kx = tx + (12 if on else 2)
        self._poly(kx, ty + 2, kx + 8, ty + 12, 3, fill=C_GOLD_BRIGHT if on else "#8d8374", outline="")
        self._text(bx + 40, by + bh / 2, ("Да" if on else "Нет") if ru else ("Yes" if on else "No"),
                   FONT_FAMILY, 11, BODY_FG, anchor="w")
        self._region(bx, by, bx + bw, by + bh, self._toggle_corrupted)
        self._text(398, label_y, "База" if ru else "Base", FONT_FAMILY, 10, MUTED_FG)
        gx, gy, gw, gh = 398, field_y, 88, 28
        use_base = bool(self._meta.get("base", True))
        self._poly(gx, gy, gx + gw, gy + gh, 3, fill="#33260f" if use_base else C_DARK,
                   outline=C_GOLD_BRIGHT if use_base else C_CARD_LINE, width=1.1)
        tx, ty = gx + 8, gy + 7
        self._poly(tx, ty, tx + 20, ty + 14, 6, fill="#3a2d17" if use_base else "#0b0f14",
                   outline=C_GOLD if use_base else "#4a3f28", width=1.0)
        kx = tx + (9 if use_base else 2)
        self._poly(kx, ty + 2, kx + 7, ty + 12, 3, fill=C_GOLD_BRIGHT if use_base else "#8d8374", outline="")
        self._text(gx + 34, gy + gh / 2, ("Да" if use_base else "Нет") if ru else ("Yes" if use_base else "No"),
                   FONT_FAMILY, 11, BODY_FG, anchor="w")
        self._region(gx, gy, gx + gw, gy + gh, self._toggle_base)
        hy = y0 + META_H
        if self._has_weapon:
            hy = self._draw_weapon_row(hy, ru)
        self._text(42, hy + 12, "Модификатор" if ru else "Modifier", FONT_FAMILY, 10, MUTED_FG, weight="semibold")
        any_selected = any(option.matched and option.selected for option in self._options)
        cbx0, cby0, cbx1, cby1 = 156, hy + 3, 234, hy + 21
        self._poly(
            cbx0, cby0, cbx1, cby1, 3,
            fill=C_DARK if any_selected else "#0c0f14",
            outline=C_CARD_LINE if any_selected else "#272219",
            width=1.0,
        )
        self._text(
            (cbx0 + cbx1) / 2.0,
            (cby0 + cby1) / 2.0,
            "Снять" if ru else "Clear",
            FONT_FAMILY,
            10,
            BODY_FG if any_selected else "#6b625a",
            anchor="center",
        )
        if any_selected:
            self._region(cbx0, cby0, cbx1, cby1, self._clear_all_mods)
        self._text(352, hy + 12, "от" if ru else "from", FONT_FAMILY, 10, MUTED_FG, anchor="center", weight="semibold")
        self._text(408, hy + 12, "до" if ru else "to", FONT_FAMILY, 10, MUTED_FG, anchor="center", weight="semibold")
        self._text(460, hy + 12, "Раскол" if ru else "Fractured", FONT_FAMILY, 10, MUTED_FG, anchor="center", weight="semibold")
        self._line(12, hy + TABLE_HEAD_H - 1, W - 12, hy + TABLE_HEAD_H - 1, C_SEP, 1.0)

    def _draw_weapon_row(self, top: float, ru: bool) -> float:
        W = self._cw / self._scale
        self._line(14, top + 1, W - 14, top + 1, C_SEP, 1.0)
        labels = {
            "dps": ("ДПС", "DPS"),
            "pdps": ("Физ. ДПС", "Phys DPS"),
            "edps": ("Стих. ДПС", "Elem DPS"),
        }
        for key, x in DPS_FIELDS:
            if key not in self._dps_vars:
                continue
            label = labels[key][0] if ru else labels[key][1]
            self._text(x, top + 8, label, FONT_FAMILY, 10, MUTED_FG)
            self._make_meta_entry(x, top + 19, self._dps_vars[key])
        return top + DPS_ROW_H

    def _subtitle_placeholder(self) -> str:
        return "Прайс-чек модов" if self._language == "ru" else "Mod price check"

    def _draw_rows(self) -> None:
        W = self._cw / self._scale
        rows_top = self._rows_top
        area_h = self._rows_area_h
        scroll = min(self._scroll, self._scroll_max)

        if not self._options:
            self._text(
                W / 2, rows_top + area_h / 2,
                ("Модов не найдено" if self._language == "ru" else "No mods found"),
                FONT_FAMILY, 13, MUTED_FG, anchor="center",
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
        x0 = 12
        x1 = W - 12
        h = y1 - y0
        if h < 6:
            return
        matched = bool(option.matched)
        selected = bool(option.selected)
        ready = matched and selected
        if index % 2 == 1:
            self._poly(x0, y0, x1, y1, 0, fill="#0f1319", outline="", width=0)
        self._line(x0, y1, x1, y1, "#272219", 1.0)

        text_x = 42
        stat_top = y0 + ROW_PY
        option_min_vars = self._min_vars[index] if index < len(self._min_vars) else []
        option_max_vars = self._max_vars[index] if index < len(self._max_vars) else []
        first_center_y = stat_top + ROW_LINE_HEIGHT / 2.0
        multi_stat = len(option.stats) > 1
        for stat_index, stat in enumerate(option.stats):
            lines = self._stat_lines(stat)
            block_h = self._stat_block_height(stat)
            stat_checked = bool(ready and stat.matched and stat.selected)
            stat_clickable = bool(matched and stat.matched)
            _draw_checkbox(
                self,
                x0 + 14,
                stat_top + ROW_LINE_HEIGHT / 2.0,
                stat_checked,
                stat_clickable,
            )
            for line_index, line in enumerate(lines):
                self._text(
                    text_x,
                    stat_top + line_index * ROW_LINE_HEIGHT,
                    line,
                    FONT_FAMILY,
                    12.5,
                    FG_TEXT if stat.matched else "#8b8578",
                    anchor="nw",
                )
            center_y = stat_top + ROW_LINE_HEIGHT / 2.0
            if stat_index < len(option_min_vars):
                self._make_entry(328, center_y, option_min_vars[stat_index], stat.matched)
            if stat_index < len(option_max_vars):
                self._make_entry(384, center_y, option_max_vars[stat_index], stat.matched)
            if stat_clickable:
                if multi_stat:
                    self._region(
                        x0, stat_top, 324, stat_top + block_h,
                        lambda o=option, s=stat: self._toggle_stat(o, s),
                    )
                else:
                    self._region(
                        x0, stat_top, 324, stat_top + block_h,
                        self._make_toggle(option),
                    )
            stat_top += block_h

        meta = self._meta_text(option)
        if meta:
            self._text(text_x, stat_top, meta, FONT_FAMILY, 10.5, MUTED_FG)

        fx0, fx1 = 438, 478
        fy0, fy1 = first_center_y - 11, first_center_y + 11
        on = bool(getattr(option, "fractured", False)) and matched
        self._poly(fx0, fy0, fx1, fy1, 3, fill="#33260f" if on else C_DARK,
                   outline=C_GOLD_BRIGHT if on else C_CARD_LINE, width=1.1)
        self._text((fx0 + fx1) / 2, first_center_y, "◆", FONT_FAMILY, 13,
                   C_GOLD_BRIGHT if on else "#8d8374", anchor="center")
        if matched:
            self._region(fx0, fy0, fx1, fy1, lambda i=index: self._toggle_fractured(i))

    def _clear_all_mods(self) -> None:
        changed = False
        for option in self._options:
            if option.matched and option.selected:
                option.selected = False
                changed = True
            for stat in option.stats:
                if stat.selected:
                    stat.selected = False
                    changed = True
        if changed:
            self._render()
            self._schedule_auto_search()

    def _toggle_fractured(self, index: int) -> None:
        if index < 0 or index >= len(self._options):
            return
        option = self._options[index]
        if not option.matched:
            return
        option.fractured = not bool(getattr(option, "fractured", False))
        self._render()
        self._schedule_auto_search()

    def _make_entry(self, x: float, center_y: float, variable, enabled: bool) -> None:
        entry = self._tk.Entry(
            self.canvas,
            textvariable=variable,
            font=self._font_spec(12.5, "semibold"),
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
        parts: list[str] = []
        kind_label = _KIND_LABELS.get(option.kind)
        affix_label = _AFFIX_LABELS.get(option.affix)
        lang = "ru" if self._language == "ru" else "en"
        if kind_label and option.kind == "desecrated":
            parts.append(kind_label[0] if lang == "ru" else kind_label[1])
        if affix_label:
            parts.append(affix_label[0] if lang == "ru" else affix_label[1])
        elif kind_label and option.kind not in ("explicit", "implicit", "desecrated"):
            parts.append(kind_label[0] if lang == "ru" else kind_label[1])
        label = " ".join(parts)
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
            for stat in option.stats:
                stat.selected = bool(option.selected and stat.matched)
            self._render()
            self._schedule_auto_search()
        return toggle

    def _toggle_stat(self, option: ModOption, stat: ModStat) -> None:
        if not (option.matched and stat.matched):
            return
        new_state = not (option.selected and stat.selected)
        stat.selected = new_state
        option.selected = any(item.matched and item.selected for item in option.stats)
        self._render()
        self._schedule_auto_search()

    def _current_search_url(self) -> str:
        if self._search_in_flight:
            return ""
        result = self._result
        if result is None:
            return ""
        return str(getattr(result, "search_url", "") or "")

    def _open_result_search(self) -> None:
        url = self._current_search_url()
        if url:
            self._open_search(url)

    def _result_lines(self) -> tuple[str, str]:
        result = self._result
        if self._search_in_flight:
            return "", ""
        if result is None:
            return "", ""
        if self._info_text_fn is not None:
            info_line = self._info_text_fn(result) or ""
        else:
            info_line = default_info_text(result, self._language)
        return "", info_line

    def _error_text(self, result) -> str:
        lang = self._language
        err = str(getattr(result, "error", "") or "")
        if err == "no_clipboard":
            return "Не удалось скопировать предмет" if lang == "ru" else "Could not copy the item"
        if err == "not_item":
            return "В буфере не текст предмета" if lang == "ru" else "Not an item in clipboard"
        if err.startswith("rate_limited"):
            from pricelens.trade_client import format_rate_limit_wait, rate_limit_seconds

            seconds = rate_limit_seconds(err)
            if seconds > 0:
                wait = format_rate_limit_wait(seconds, lang)
                if lang == "ru":
                    return f"Лимит запросов trade2 — попробуйте через {wait}"
                return f"Trade2 rate limit — try again in {wait}"
            return "Лимит запросов trade2 — попробуйте позже" if lang == "ru" else "Trade2 rate limit — try again later"
        if err in ("unresolved_item", "not_found") or int(getattr(result, "total", 0) or 0) == 0:
            return "Цена не найдена" if lang == "ru" else "Price not found"
        return "Не удалось проверить цену" if lang == "ru" else "Price check failed"

    def _open_search(self, url: str) -> None:
        try:
            if self._on_open_url is not None:
                self._on_open_url(url)
        except Exception:
            pass

    def meta_payload(self) -> dict:
        level = None
        raw_level = str(self._meta.get("level") or "").strip()
        if raw_level:
            try:
                level = int(raw_level)
            except ValueError:
                level = None
        payload = {
            "level": level,
            "rarity": self._meta.get("rarity") or "rare",
            "corrupted": bool(self._meta.get("corrupted")),
            "base": bool(self._meta.get("base", True)),
        }
        dps_vars = getattr(self, "_dps_vars", None) or {}
        equipment: dict[str, dict] = {}
        for key, _x in DPS_FIELDS:
            var = dps_vars.get(key)
            if var is None:
                continue
            try:
                text = str(var.get() or "").strip()
            except Exception:
                text = ""
            value = parse_number(text)
            if value is not None and value > 0:
                equipment[key] = {"min": value}
        if equipment:
            payload["equipment"] = equipment
        return payload

    def _cancel_auto_search(self) -> None:
        job = getattr(self, "_auto_job", None)
        if job is None:
            return
        self._auto_job = None
        try:
            self.window.after_cancel(job)
        except Exception:
            pass

    def _schedule_auto_search(self, delay_ms: int = AUTO_SEARCH_DELAY_MS) -> None:
        if getattr(self, "_closed", False):
            return
        self._cancel_auto_search()
        try:
            self._auto_job = self.window.after(delay_ms, self._auto_search_now)
        except Exception:
            self._auto_job = None

    def _auto_search_now(self) -> None:
        self._auto_job = None
        if not getattr(self, "_closed", False):
            self._start_search()

    def _start_search(self) -> None:
        self._cancel_auto_search()
        if self._search_in_flight:
            self._auto_pending = True
            return
        self._search_in_flight = True
        self._auto_pending = False
        self._result = None
        self._sync_listing(rows=[], status="", searching=True)
        try:
            if self._on_search is not None:
                self._on_search(selected_filters(self._options), self.meta_payload())
        except Exception:
            self._search_in_flight = False
            self._render()

    def _apply_result(self, result) -> None:
        self._result = result
        self._search_in_flight = False
        rows = list(getattr(result, "listings", []) or [])
        status = ""
        if not rows:
            error_text = self._error_text(result)
            if error_text not in ("Цена не найдена", "Price not found"):
                status = error_text
        _price_line, info_line = self._result_lines()
        self._sync_listing(
            rows=rows,
            status=status,
            searching=False,
            info_line=info_line,
        )
        if getattr(self, "_auto_pending", False):
            self._auto_pending = False
            self._schedule_auto_search(AUTO_SEARCH_RETRY_MS)

    def post_result(self, result) -> None:
        try:
            self._queue.put(result)
        except Exception:
            pass

    def _listing_closed(self) -> None:
        self._listing = None
        self._listing_offset = None

    def _sync_listing(
        self,
        rows=None,
        status: str = "",
        searching: bool = False,
        info_line: str = "",
    ) -> None:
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
                    on_open_search=self._open_result_search,
                    on_search=self._start_search,
                )
            except Exception:
                self._listing = None
                return
        try:
            self._listing.update_content(
                rows=rows,
                status=status,
                searching=searching,
                search_url=self._current_search_url(),
                info_line=info_line,
            )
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
        self._cancel_auto_search()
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
