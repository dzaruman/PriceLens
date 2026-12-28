from __future__ import annotations

import math
import queue
import re
import sys
import textwrap
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from pricelens.item_text import Item, parse_uses_line
from pricelens.mod_stats import ModStats
from pricelens.trade_query import TABLET_USES_STAT_ID, resolve_category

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

PANEL_W = 844
HEADER_H = 52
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
FIELD_W = 46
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
# У плиток начальные границы значений модов ниже ролла на 20 %: так в выборку попадает
# больший диапазон лотов (у обычных предметов — 10 %).
TABLET_DISCOUNT_PERCENT = 20.0

# Единое окно прайс-чека: свойства сверху (две колонки аффиксов), лоты и превью снизу.
PIPELINE_H = 0
MODS_COL_W = PANEL_W
UNIFIED_W = MODS_COL_W
LISTING_COL_W = 520
PREVIEW_COL_W = 318
BOTTOM_PAD = 2

# Верхняя часть окна: две колонки «Префиксы» и «Суффиксы» и блок «Прочие моды».
SIDE_PAD = 12.0
COL_GAP = 10.0
AFFIX_COL_W = (MODS_COL_W - SIDE_PAD * 2.0 - COL_GAP) / 2.0
PREFIX_COL_X = SIDE_PAD
SUFFIX_COL_X = SIDE_PAD + AFFIX_COL_W + COL_GAP
OTHER_COL_X = SIDE_PAD
OTHER_COL_W = MODS_COL_W - SIDE_PAD * 2.0
COL_HEAD_H = 34.0
COL_TABLE_HEAD_H = 24.0
OTHER_TOP_GAP = 4.0
OTHER_HEAD_H = 26.0
OTHER_GAP = 8.0
ROW_PAD_X = 10.0
ROW_CHECK_COL = 16.0
ROW_GAP_X = 5.0
ROW_FRACT_W = 26.0
STACKED_LISTING_ROWS = 8
STACKED_LISTING_MIN_ROWS = 5
MODS_FOOTER_H = 46
LISTING_HEADER_BLOCK = 84
LISTING_FOOTER_H = 46

# Список уникальных предметов испытания в левой колонке (вместо строк модов).
TRIAL_GROUP_H = 26
TRIAL_ROW_H = 28
TRIAL_NAME_X = 42
TRIAL_BASE_X = 224
TRIAL_PRICE_RIGHT = MODS_COL_W - 14

# Положение подписей мета-полей: ширины полей в верхней строке окна.
META_FIELD_WIDTHS = {
    "level": 64.0,
    "rarity": 116.0,
    "corrupted": 66.0,
    "base": 66.0,
    "sockets": 50.0,
    "unidentified": 90.0,
}

# Горизонтальная прокрутка текста свойств (модов)
PROP_TEXT_X = 42.0
PROP_TEXT_RIGHT = 324.0
PROP_VIEW_W = PROP_TEXT_RIGHT - PROP_TEXT_X
PROP_HBAR_H = 4.5

# Бар диапазона для числовых свойств (ползунок с двумя регулируемыми сторонами)
# Код бара оставлен, но пока скрыт: False — не рисовать и не занимать место в строках.
PROP_RANGE_BARS_ENABLED = False
PROP_RANGE_H = 16.0
PROP_RANGE_GAP = 3.0
PROP_RANGE_BOTTOM_PAD = 4.0
PROP_RANGE_HANDLE_HIT = 7.0
C_RANGE_FILL = "#b8925a"
C_RANGE_HANDLE = C_GOLD_BRIGHT
C_RANGE_HANDLE_EDGE = "#16110a"

_CURRENCY_SORT_FACTORS = {
    "divine": 1.0,
    "exalted": 1.0 / 25.0,
    "chaos": 1.0 / 10.0,
    "mirror": 1000.0,
    "regal": 0.02,
    "alchemy": 0.005,
    "augment": 0.001,
    "augmentation": 0.001,
    "transmute": 0.0005,
    "transmutation": 0.0005,
}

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
# У плиток уровень предмета не показывается: колонки «Выставлен» и «Продавец» сдвинуты влево.
LISTING_COLUMNS_WITHOUT_ILVL = (
    ("price", 14, 154),
    ("indexed", 170, 92),
    ("seller", 264, 154),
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


def discounted_number(value, percent: float = 10.0) -> float | None:
    """Снимает percent % со значения мода с округлением результата в большую сторону."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    if number.is_integer():
        reduced = number * (100 - percent) / 100
        return math.ceil(reduced)
    reduced = number * (100 - percent) / 100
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


_STAT_NEGATIVE_RE = re.compile(
    r"(?:минус|отрицательн|\bnegative\b|\bminus\b)",
    re.IGNORECASE,
)
_STAT_MINUS_NUMBER_RE = re.compile(r"(?:^|[\s(])[-−–]\s*\d")
_STAT_NEGATIVE_ID_TOKENS = ("negative", "minus")


def _stat_allows_negative(stat: ModStat) -> bool:
    """Может ли свойство уходить в отрицательные значения."""
    value = getattr(stat, "value", None)
    if value is not None:
        try:
            if float(value) < 0:
                return True
        except (TypeError, ValueError):
            pass
    text = f"{getattr(stat, 'text', '') or ''}\n{getattr(stat, 'raw', '') or ''}"
    if _STAT_MINUS_NUMBER_RE.search(text):
        return True
    low = text.lower().replace("ё", "е")
    if _STAT_NEGATIVE_RE.search(low):
        return True
    stat_id = str(getattr(stat, "stat_id", "") or "").lower()
    return any(token in stat_id for token in _STAT_NEGATIVE_ID_TOKENS)


def _stat_value_step(stat: ModStat) -> tuple[float, int]:
    """Шаг изменения значения и число знаков после запятой."""
    decimal = False
    for field_name in ("min_text", "max_text"):
        raw = str(getattr(stat, field_name, "") or "")
        if "." in raw or "," in raw:
            decimal = True
            break
    value = getattr(stat, "value", None)
    try:
        number = float(value)
        if abs(number - round(number)) > 1e-9:
            decimal = True
    except (TypeError, ValueError):
        pass
    return (0.1, 1) if decimal else (1.0, 0)


def _stat_bar_domain(stat: ModStat) -> tuple[float, float, float, int] | None:
    """Границы шкалы бара (low, high, step, digits) для числового свойства."""
    value = getattr(stat, "value", None)
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    step, digits = _stat_value_step(stat)

    def ceil_step(raw: float) -> float:
        return round(math.ceil(round(raw / step, 9)) * step, 6)

    def floor_step(raw: float) -> float:
        return round(math.floor(round(raw / step, 9)) * step, 6)

    magnitude = abs(number) if abs(number) > 1e-9 else step
    if _stat_allows_negative(stat):
        if number < 0:
            low = floor_step(number * 1.5)
            high = ceil_step(max(magnitude * 0.5, step))
        else:
            low = -ceil_step(max(magnitude * 0.5, step))
            high = ceil_step(number * 1.5)
    else:
        low = 0.0
        high = ceil_step(max(number * 1.5, step))
    if high <= low:
        high = round(low + step, 6)
    return low, high, step, digits


def _stat_has_range_bar(stat: ModStat) -> bool:
    return bool(getattr(stat, "matched", False)) and _stat_bar_domain(stat) is not None


def _bar_value_at(ratio: float, low: float, high: float, step: float) -> float:
    """Значение бара по доле 0..1 с округлением к шагу."""
    ratio = max(0.0, min(1.0, float(ratio)))
    span = float(high) - float(low)
    if span <= 0.0 or step <= 0.0:
        return float(low)
    raw = float(low) + span * ratio
    steps = math.floor(round((raw - float(low)) / step, 9) + 0.5)
    value = float(low) + steps * step
    value = max(float(low), min(float(high), value))
    return round(value, 6)


def _format_bar_value(value: float, digits: int) -> str:
    if digits <= 0:
        return str(int(round(float(value))))
    return format_number(round(float(value), digits))


def _build_stat_option(
    text: str, raw: str, values, kind: str, match, fractured_match, discount_percent: float = 10.0
) -> ModStat:
    value = values[0] if values else None
    better = match.better if match else 1
    placeholders = match.placeholders if match else 1
    min_text = ""
    max_text = ""
    if match and value is not None and placeholders == 1 and better != 0:
        adjusted = discounted_number(value, discount_percent)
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


def _build_uses_stat(text: str, raw: str, value: int, discount_percent: float = 0.0) -> ModStat:
    """Свойство плитки «Осталось зарядов - N» / «N uses remaining» как фильтр trade2.

    С discount_percent > 0 нижняя граница зарядов снижается на этот процент (например, 10 → 8),
    чтобы охватить лоты с меньшим остатком зарядов.
    """
    low = value
    if discount_percent > 0:
        adjusted = discounted_number(value, discount_percent)
        if adjusted is not None:
            low = int(adjusted)
    return ModStat(
        text=text,
        raw=raw,
        kind="implicit",
        stat_id=TABLET_USES_STAT_ID,
        stat_ids=[TABLET_USES_STAT_ID],
        matched=True,
        value=float(value),
        better=1,
        placeholders=1,
        min_text=str(low),
        max_text=str(value),
        selected=True,
    )


def build_mod_options(item: Item | None, mod_stats: ModStats | None, language: str = "ru") -> list[ModOption]:
    if item is None:
        return []
    lang = _lang_code(language)
    stats = mod_stats or ModStats()
    weapon = bool(item.is_weapon)
    is_tablet = item.uses_remaining is not None or resolve_category(item) == "map.tablet"
    discount_percent = TABLET_DISCOUNT_PERCENT if is_tablet else 10.0
    uses_discount = TABLET_DISCOUNT_PERCENT if is_tablet else 0.0
    options: list[ModOption] = []
    for mod in item.mods:
        mod_kind = mod.kind if mod.kind in _MATCH_KINDS else "explicit"
        stat_options: list[ModStat] = []
        for line in mod.stat_lines():
            kind = line.kind if line.kind in _MATCH_KINDS else mod_kind
            uses = parse_uses_line(line.text)
            if uses is None and line.raw:
                uses = parse_uses_line(line.raw)
            if uses is not None:
                stat_options.append(_build_uses_stat(line.text, line.raw, uses, uses_discount))
                continue
            match = stats.match(line.text, lang, kind, weapon=weapon)
            if match is None and line.raw:
                match = stats.match(line.raw, lang, kind, weapon=weapon)
            fractured_match = stats.match_kind(line.text, lang, "fractured", weapon=weapon)
            if fractured_match is None and line.raw:
                fractured_match = stats.match_kind(line.raw, lang, "fractured", weapon=weapon)
            stat_options.append(
                _build_stat_option(
                    line.text, line.raw, line.values, kind, match, fractured_match, discount_percent
                )
            )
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
    # Один id на мод: trade2 отклоняет запросы с десятками фильтров
    # («Query is too complex»). Основной id соответствует типу мода.
    for stat_id in [stat.stat_id] + list(stat.stat_ids or []):
        if stat_id:
            return [stat_id]
    return []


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


def mod_menu_title(item) -> str:
    """Заголовок окна прайс-чека: категория предмета и название базы."""
    title = str((item.name if item.is_unique else (item.base_type or item.name)) or "PriceLens")
    category = str(getattr(item, "item_class", "") or "").strip()
    if category:
        return f"{category} · {title}"
    return title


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
    def __init__(
        self,
        parent,
        language: str = "ru",
        on_close=None,
        on_move=None,
        on_open_search=None,
        on_search=None,
        is_tablet: bool = False,
        show_level: bool | None = None,
    ) -> None:
        import tkinter as tk

        self._tk = tk
        self._parent = parent
        self._language = _lang_code(language)
        self._is_tablet = bool(is_tablet)
        self._show_level = (not self._is_tablet) if show_level is None else bool(show_level)
        self._on_close = on_close
        self._on_move = on_move
        self._on_open_search = on_open_search
        self._on_search = on_search
        self._search_url = ""
        self._info_line = ""
        self._button_rect = None
        self._scale = self._detect_scale(parent)
        self._cw = max(1, int(round(LISTING_W * self._scale)))
        self._currency_cache: dict[str, str] = {}
        self._icon_cache: dict[str, object] = {}
        self._rows: list[dict] = []
        self._status = ""
        self._searching = False
        self._closed = False
        self._drag = None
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
            self._search_url = str(search_url or "")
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

        columns = self._columns()
        header_labels = self._column_headers()
        for (key, x, width), label in zip(columns, header_labels):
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
                for (key, x, width), value in zip(columns, values):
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
            self._text(W - 16, 17, hint, FONT_FAMILY, 10.5, hint_color, anchor="e", weight="semibold")

        self._draw_footer(W, H)

    def _draw_footer(self, W: float, H: float) -> None:
        self._button_rect = None
        footer_top = H - LISTING_FOOTER_H
        self._line(14, footer_top, W - 14, footer_top, C_SEP, 1.0)
        if self._info_line:
            self._text(16, footer_top + 12, _fit(self._info_line, 34), FONT_FAMILY, 11.5, BODY_FG)

        by1 = H - 10
        by0 = by1 - 28
        by_mid = (by0 + by1) / 2.0

        bx1 = W - 14
        bx0 = bx1 - 126
        disabled = not self._search_url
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

    def _columns(self) -> tuple:
        """Колонки списка лотов: у плиток и камней уровень предмета не показывается."""
        if not self._show_level:
            return LISTING_COLUMNS_WITHOUT_ILVL
        return LISTING_COLUMNS

    def _column_headers(self) -> list[str]:
        if not self._show_level:
            return ["Цена", "Выставлен", "Продавец"] if self._language == "ru" else ["Price", "Listed", "Seller"]
        if self._language == "ru":
            return ["Цена", "Уровень", "Выставлен", "Продавец"]
        return ["Price", "Level", "Listed", "Seller"]

    def _row_values(self, row: dict) -> list[str]:
        price = _fit(row.get("price") or "—", 21)
        ilvl = row.get("ilvl")
        level = "—" if ilvl in (None, "") else str(ilvl)
        when = _fit(format_indexed(row.get("indexed"), self._language), 14)
        seller = _fit(row.get("seller") or "—", 21)
        if not self._show_level:
            return [price, when, seller]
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
        if self._button_rect is not None:
            x0, y0, x1, y1 = self._button_rect
            if x0 <= lx <= x1 and y0 <= ly <= y1:
                self._open_site()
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
        sockets = data.get("sockets") if isinstance(data.get("sockets"), list) else []
        socket_items = [socket for socket in sockets if isinstance(socket, dict)]
        if socket_items:
            symbols = " ".join("●" if socket.get("filled") else "○" for socket in socket_items)
            lines.append((
                f"Гнёзда: {symbols}" if self._language == "ru" else f"Sockets: {symbols}",
                "#c9a35a",
            ))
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
            parts = [part.strip() for part in text.replace("\r\n", "\n").replace("\r", "\n").split("\n") if part.strip()]
            for part in parts:
                if kind == "rune":
                    lines.append((f"● {_fit(part, 34)}", color))
                else:
                    lines.append((_fit(part, 36), color))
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
        trial_rows=None,
        trial_status: str = "",
        trial_searching: bool = False,
    ) -> None:
        import tkinter as tk

        self._tk = tk
        self._parent = parent
        self._title = str(title or "PriceLens")
        self._subtitle = str(subtitle or "")
        self._language = _lang_code(language)
        self._options = list(options or [])
        self._trial_rows = [row for row in (trial_rows or []) if isinstance(row, dict)]
        self._is_trial = bool(self._trial_rows)
        self._trial_status = str(trial_status or "")
        self._trial_searching = bool(trial_searching)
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
        # Отдельное окно списка больше не создаётся: лоты и превью встроены в это окно.
        # Атрибут оставлен для совместимости проверок попадания курсора.
        self._listing: ListingWindow | None = None
        self._listing_offset: tuple[int, int] | None = None
        self._rows: list[dict] = []
        self._status = ""
        self._searching = False
        self._info_line = ""
        self._selected_listing: int | None = None
        self._sort = "price-asc"
        self._toast_text = ""
        self._toast_job = None
        self._icon_cache: dict[str, object] = {}
        self._hscroll: dict[int, float] = {}
        self._hbars: list[dict] = []
        self._hbar_drag: dict | None = None
        self._range_bars: list[dict] = []
        self._range_drag: dict | None = None
        self._fonts: dict = {}
        self._click_was_down = _left_button_pressed()
        meta = dict(item_meta or {})
        rarity = str(meta.get("rarity") or "rare").lower()
        if rarity not in ("normal", "magic", "rare", "unique", "currency"):
            rarity = "rare"
        self._is_tablet = bool(meta.get("tablet"))
        self._is_currency = rarity == "currency"
        self._meta = {
            # У плиток уровень предмета скрыт и в поиске не участвует.
            "level": "" if self._is_tablet else str(meta.get("level") or ""),
            "rarity": rarity,
            "corrupted": bool(meta.get("corrupted")),
            "base": True if (self._is_tablet or self._is_currency) else bool(meta.get("base", False)),
            "unidentified": bool(meta.get("unidentified")),
            "sockets": str(meta.get("sockets") or ""),
        }
        weapon = meta.get("weapon") if isinstance(meta.get("weapon"), dict) else {}
        self._weapon = {
            key: weapon.get(key)
            for key in ("dps", "pdps", "edps")
            if weapon.get(key) is not None
        }
        self._has_weapon = bool(self._weapon)
        self._weapon_h = DPS_ROW_H if self._has_weapon else 0.0

        self._scale = self._detect_scale(parent)
        try:
            screen_px_w = float(parent.winfo_screenwidth())
            if UNIFIED_W * self._scale > screen_px_w - 24.0:
                self._scale = max(0.70, (screen_px_w - 24.0) / UNIFIED_W)
        except Exception:
            pass
        self._cw = max(1, int(round(UNIFIED_W * self._scale)))

        screen_h = self._screen_height()
        available_total = max(320.0, screen_h - 28.0)
        self._compute_layout(available_total)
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
        self._sockets_var = tk.StringVar(master=self.window, value=self._meta["sockets"])
        self._sockets_var.trace_add(
            "write",
            lambda *_a, v=self._sockets_var: (self._meta.__setitem__("sockets", v.get()), self._schedule_auto_search()),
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

    def _font_for(self, size: float, weight: str = "normal"):
        key = (size, weight)
        cached = self._fonts.get(key)
        if cached is not None:
            return cached
        try:
            import tkinter.font as tkfont

            spec = self._font_spec(size, weight)
            font = tkfont.Font(family=spec[0], size=spec[1], weight=spec[2])
        except Exception:
            font = None
        self._fonts[key] = font
        return font

    def _text_width(self, text: str, size: float = 12.5, weight: str = "normal") -> float:
        value = str(text or "")
        if not value:
            return 0.0
        font = self._font_for(size, weight)
        if font is not None:
            try:
                return float(font.measure(value)) / self._scale
            except Exception:
                pass
        return len(value) * 6.2

    def _visible_slice(self, text: str, offset: float, view_w: float, size: float = 12.5, weight: str = "normal") -> str:
        """Видимый фрагмент текста при горизонтальной прокрутке (по границам символов)."""
        value = str(text or "")
        if not value:
            return ""
        font = self._font_for(size, weight)
        if font is None:
            return _fit(value, max(1, int(view_w / 6.2)))
        try:
            widths = [float(font.measure(ch)) / self._scale for ch in value]
        except Exception:
            return value
        total = sum(widths)
        if total <= view_w:
            return value
        start = 0
        passed = 0.0
        while start < len(value) and passed < offset:
            passed += widths[start]
            start += 1
        # если offset попал внутрь символа, не показываем его обрезанным слева
        end = start
        used = 0.0
        while end < len(value) and used + widths[end] <= view_w:
            used += widths[end]
            end += 1
        return value[start:end]

    def _stat_block_height(self, stat: ModStat) -> float:
        if PROP_RANGE_BARS_ENABLED and _stat_has_range_bar(stat):
            return max(ROW_LINE_HEIGHT + PROP_RANGE_GAP + PROP_RANGE_H + PROP_RANGE_BOTTOM_PAD, FIELD_H + 2)
        return max(ROW_LINE_HEIGHT + PROP_HBAR_H + 4.0, FIELD_H + 2)

    def _row_height(self, option: ModOption) -> float:
        stats_h = sum(self._stat_block_height(stat) for stat in option.stats)
        meta_h = META_HEIGHT if self._meta_text(option) else 0.0
        return ROW_PY * 2 + stats_h + meta_h

    def _trial_layout_geometry(self) -> list[tuple[float, float, str, dict | None]]:
        entries: list[tuple[float, float, str, dict | None]] = []
        y = 0.0
        last_group = None
        for row in getattr(self, "_trial_rows", None) or []:
            group = str(row.get("group") or "")
            if group and group != last_group:
                entries.append((y, TRIAL_GROUP_H, group, None))
                y += TRIAL_GROUP_H
            last_group = group
            entries.append((y, TRIAL_ROW_H, "", row))
            y += TRIAL_ROW_H
        return entries

    def _option_column(self, option: ModOption) -> str:
        """Колонка свойства: префикс, суффикс или прочие моды."""
        affix = str(getattr(option, "affix", "") or "")
        if affix == "prefix":
            return "prefix"
        if affix == "suffix":
            return "suffix"
        return "other"

    def _partition_options(self) -> dict[str, list[tuple[int, ModOption]]]:
        parts: dict[str, list[tuple[int, ModOption]]] = {"prefix": [], "suffix": [], "other": []}
        for index, option in enumerate(getattr(self, "_options", None) or []):
            parts[self._option_column(option)].append((index, option))
        return parts

    def _rows_for_items(self, items) -> tuple[list[tuple[float, float, ModOption, int]], float]:
        rows: list[tuple[float, float, ModOption, int]] = []
        y = 0.0
        for index, option in items:
            h = self._row_height(option)
            rows.append((y, h, option, index))
            y += h + ROW_GAP
        if rows:
            y -= ROW_GAP
        return rows, max(0.0, y)

    @staticmethod
    def _row_metrics(col_w: float) -> dict:
        """Горизонтальные координаты строки свойства относительно левого края колонки."""
        width = float(col_w)
        text_x = ROW_PAD_X + ROW_CHECK_COL + ROW_GAP_X
        frac_cx = width - ROW_PAD_X - ROW_FRACT_W / 2.0
        max_x = width - ROW_PAD_X - ROW_FRACT_W - ROW_GAP_X - FIELD_W
        min_x = max_x - FIELD_W - ROW_GAP_X
        text_w = max(40.0, min_x - ROW_GAP_X - text_x)
        return {
            "width": width,
            "check_cx": ROW_PAD_X + ROW_CHECK_COL / 2.0,
            "text_x": text_x,
            "text_w": text_w,
            "min_x": min_x,
            "max_x": max_x,
            "min_cx": min_x + FIELD_W / 2.0,
            "max_cx": max_x + FIELD_W / 2.0,
            "frac_cx": frac_cx,
        }

    def _layout_height(self) -> float:
        if getattr(self, "_is_trial", False):
            entries = self._trial_layout_geometry()
            return float(entries[-1][0] + entries[-1][1]) if entries else 0.0
        parts = self._partition_options()
        _, prefix_h = self._rows_for_items(parts["prefix"])
        _, suffix_h = self._rows_for_items(parts["suffix"])
        return max(prefix_h, suffix_h)

    def _compute_layout(self, available_total: float) -> None:
        """Геометрия окна: свойства сверху по содержимому, лоты и превью снизу."""
        is_trial = bool(getattr(self, "_is_trial", False))
        base_top = PIPELINE_H + HEADER_H + META_H + getattr(self, "_weapon_h", 0.0)
        if is_trial:
            self._other_geom = []
            self._other_content_h = 0.0
            self._other_head_top = None
            self._columns_top = base_top + TABLE_HEAD_H
            self._rows_top = self._columns_top
        else:
            parts = self._partition_options()
            self._other_geom, self._other_content_h = self._rows_for_items(parts["other"])
            if self._other_geom:
                self._other_head_top = base_top + OTHER_TOP_GAP
                other_block_h = OTHER_TOP_GAP + OTHER_HEAD_H + self._other_content_h + OTHER_GAP
            else:
                self._other_head_top = None
                other_block_h = 0.0
            self._columns_top = base_top + other_block_h
            self._rows_top = self._columns_top + COL_HEAD_H + COL_TABLE_HEAD_H

        content_rows_h = max(self._layout_height(), 80.0)
        listing_rows = STACKED_LISTING_ROWS
        bottom_h = LISTING_HEADER_BLOCK + listing_rows * LISTING_ROW_H + LISTING_FOOTER_H
        top_fixed = self._rows_top + MODS_FOOTER_H
        if top_fixed + content_rows_h + bottom_h > available_total:
            max_bottom = available_total - top_fixed - 80.0
            if max_bottom < bottom_h:
                fit_rows = int((max_bottom - LISTING_HEADER_BLOCK - LISTING_FOOTER_H) // LISTING_ROW_H)
                listing_rows = max(STACKED_LISTING_MIN_ROWS, min(STACKED_LISTING_ROWS, fit_rows))
                bottom_h = LISTING_HEADER_BLOCK + listing_rows * LISTING_ROW_H + LISTING_FOOTER_H
        self._listing_rows_visible = listing_rows
        self._bottom_h = bottom_h
        room = available_total - top_fixed - bottom_h
        self._rows_area_h = max(80.0, min(content_rows_h, room))
        self._scroll_max = max(0.0, content_rows_h - self._rows_area_h)
        self._top_h = self._rows_top + self._rows_area_h + MODS_FOOTER_H
        self._bottom_top = self._top_h
        self._h_logical = self._top_h + self._bottom_h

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
        self._hbars = []
        self._range_bars = []
        self._draw_bg()
        self._draw_column_separators()
        self._draw_header()
        self._draw_meta()
        self._draw_rows()
        self._draw_mods_footer()
        self._draw_listings_column()
        self._draw_preview_column()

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

    def _mods_counts(self) -> tuple[int, int]:
        matched = sum(1 for option in self._options if option.matched)
        selected = sum(1 for option in self._options if option.matched and option.selected)
        return selected, matched

    def _manual_search(self) -> None:
        self._cancel_auto_search()
        if not self._closed:
            self._start_search()

    def _draw_column_separators(self) -> None:
        H = self._h_logical
        bottom_top = getattr(self, "_bottom_top", H)
        self._line(12, bottom_top, MODS_COL_W - 12, bottom_top, C_SEP, 1.0)
        sep_x = BOTTOM_PAD + LISTING_COL_W
        self._line(sep_x, bottom_top + 10.0, sep_x, H - 10.0, "#1d2330", 1.0)

    def _draw_mods_footer(self) -> None:
        bottom_top = getattr(self, "_bottom_top", self._h_logical)
        ru = self._language == "ru"
        y_line = bottom_top - MODS_FOOTER_H
        self._line(12, y_line, MODS_COL_W - 12, y_line, C_SEP, 1.0)
        if getattr(self, "_is_trial", False):
            if getattr(self, "_trial_searching", False):
                status = "Загрузка цен poe.ninja…" if ru else "Loading poe.ninja prices…"
            elif getattr(self, "_trial_status", ""):
                status = self._trial_status
            else:
                count = len(getattr(self, "_trial_rows", None) or [])
                status = (f"Уникальных предметов: {count} · poe.ninja" if ru else f"Unique items: {count} · poe.ninja")
            self._text(16, y_line + MODS_FOOTER_H / 2.0, _fit(status, 58), FONT_FAMILY, 11.5, MUTED_FG, anchor="w")
            return
        selected, matched = self._mods_counts()
        count_text = f"Выбрано {selected} из {matched}" if ru else f"Selected {selected} of {matched}"
        self._text(16, y_line + MODS_FOOTER_H / 2.0, count_text, FONT_FAMILY, 11.5, MUTED_FG, anchor="w")

        by1 = bottom_top - 9.0
        by0 = by1 - 28.0
        clear_w = 66.0
        cx1 = MODS_COL_W - 14.0
        cx0 = cx1 - clear_w

        can_clear = selected > 0
        self._poly(cx0, by0, cx1, by1, 4, fill=C_DARK if can_clear else "#0c0f14",
                   outline=C_GOLD if can_clear else C_CARD_LINE, width=1.1)
        self._text((cx0 + cx1) / 2.0, (by0 + by1) / 2.0, "Снять" if ru else "Clear", FONT_FAMILY,
                   11.5, FG_TEXT if can_clear else "#6b625a", anchor="center")
        if can_clear:
            self._region(cx0, by0, cx1, by1, self._clear_all_mods)

    def _price_value(self, row: dict) -> float:
        text = str(row.get("price") or "").replace(",", ".")
        digits = ""
        dot_seen = False
        for ch in text:
            if ch.isdigit():
                digits += ch
            elif ch == "." and not dot_seen:
                digits += ch
                dot_seen = True
            elif digits:
                break
        try:
            amount = float(digits)
        except ValueError:
            amount = 0.0
        currency = str(row.get("currency") or "").strip().lower()
        return amount * _CURRENCY_SORT_FACTORS.get(currency, 1.0)

    def _sorted_rows(self) -> list[dict]:
        rows = list(self._rows[:LISTING_MAX_ROWS])
        if self._sort == "price-desc":
            rows.sort(key=self._price_value, reverse=True)
        elif self._sort == "fresh":
            rows.sort(key=lambda r: str(r.get("indexed") or ""), reverse=True)
        else:
            rows.sort(key=self._price_value)
        return rows

    def _set_sort(self, key: str) -> None:
        if key not in ("price-asc", "price-desc", "fresh"):
            return
        self._sort = key
        self._selected_listing = 0 if self._rows else None
        self._render()

    def _select_listing(self, index: int) -> None:
        if index < 0 or index >= len(self._rows):
            return
        self._selected_listing = index
        self._render()

    def _listing_summary(self) -> str:
        ru = self._language == "ru"
        if self._searching and not self._rows:
            return "Ищу похожие предметы…" if ru else "Searching similar items…"
        result = self._result
        if result is None:
            return ""
        rows = self._rows
        total = int(getattr(result, "total", 0) or 0)
        partial = bool(getattr(result, "partial", False))
        if not rows and not partial and total <= 0:
            error_text = self._error_text(result)
            if error_text and error_text not in ("Цена не найдена", "Price not found"):
                return error_text
            return "Ничего не найдено" if ru else "Nothing found"
        price_text = ""
        if self._price_text_fn is not None:
            try:
                price_text = self._price_text_fn(result) or ""
            except Exception:
                price_text = ""
        if not price_text and getattr(result, "price_div", None):
            price_text = default_price_text(result)
        info = self._info_line
        parts: list[str] = []
        if price_text:
            parts.append((f"Медиана {price_text}" if ru else f"Median {price_text}"))
        if info:
            parts.append(info)
        elif total:
            parts.append((f"{total} лотов" if ru else f"{total} listings"))
        return " · ".join(parts)

    def _currency_photo(self, currency: str):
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

    def _draw_listings_column(self) -> None:
        x0 = BOTTOM_PAD
        Wc = LISTING_COL_W
        top = getattr(self, "_bottom_top", PIPELINE_H)
        H = self._h_logical
        ru = self._language == "ru"
        self._text(x0 + Wc / 2.0, top + 12, "Найденные предметы" if ru else "Listings",
                   FONT_FAMILY, 14, NAME_FG, anchor="n", weight="bold")
        summary = self._listing_summary()
        if summary:
            self._text(x0 + Wc / 2.0, top + 36, _fit(summary, 80), FONT_FAMILY, 11.5, MUTED_FG, anchor="n")

        is_tablet = getattr(self, "_is_tablet", False)
        head_y = top + LISTING_HEADER_BLOCK - 22.0
        if is_tablet:
            # У плиток уровень предмета не показывается — колонки сдвинуты влево.
            headers = ("Цена", "Выставлен", "Продавец") if ru else ("Price", "Listed", "Seller")
            columns = (14.0, 160.0, 300.0)
        else:
            headers = ("Цена", "Ур.", "Выставлен", "Продавец") if ru else ("Price", "Lvl", "Listed", "Seller")
            columns = (14.0, 154.0, 208.0, 330.0)
        for rx, label in zip(columns, headers):
            self._text(x0 + rx, head_y, label, FONT_FAMILY, 10.5, MUTED_FG, weight="semibold")
        self._line(x0 + 12, top + LISTING_HEADER_BLOCK - 2.0, x0 + Wc - 12, top + LISTING_HEADER_BLOCK - 2.0, C_SEP, 1.0)

        rows_top = top + LISTING_HEADER_BLOCK
        footer_top = H - LISTING_FOOTER_H
        max_visible = max(0, min(LISTING_MAX_ROWS, int((footer_top - rows_top) // LISTING_ROW_H)))
        if hasattr(self, "_listing_rows_visible"):
            max_visible = min(max_visible, int(self._listing_rows_visible))
        rows = self._sorted_rows()

        if self._searching and not rows:
            for i in range(min(max_visible, 7)):
                yy = rows_top + i * LISTING_ROW_H
                self._poly(x0 + 14, yy + 9, x0 + 104, yy + 17, 3, fill="#171c24", outline="")
                if not is_tablet:
                    self._poly(x0 + 154, yy + 9, x0 + 182, yy + 17, 3, fill="#171c24", outline="")
                    self._poly(x0 + 208, yy + 9, x0 + 292, yy + 17, 3, fill="#171c24", outline="")
                    self._poly(x0 + 330, yy + 9, x0 + 448, yy + 17, 3, fill="#171c24", outline="")
                else:
                    self._poly(x0 + 160, yy + 9, x0 + 240, yy + 17, 3, fill="#171c24", outline="")
                    self._poly(x0 + 300, yy + 9, x0 + 408, yy + 17, 3, fill="#171c24", outline="")
        elif not rows:
            if self._status:
                text = self._status
            elif self._result is not None or self._searching:
                text = "Ничего не найдено" if ru else "No listings found"
            else:
                text = "Измените фильтры, чтобы загрузить лоты" if ru else "Adjust filters to load listings"
            center_y = (rows_top + footer_top) / 2.0
            self._text(x0 + Wc / 2.0, center_y, _fit(text, 64), FONT_FAMILY, 12, MUTED_FG, anchor="center")
        else:
            shown = min(len(rows), max_visible)
            for index in range(shown):
                row = rows[index]
                yy = rows_top + index * LISTING_ROW_H
                selected = self._selected_listing == index
                if selected:
                    self._poly(x0 + 8, yy + 1, x0 + Wc - 8, yy + LISTING_ROW_H - 2, 3, fill="#1b170f", outline="#5c4b2f", width=1.0)
                    self._line(x0 + 8, yy + 2, x0 + 8, yy + LISTING_ROW_H - 3, C_GOLD_BRIGHT, 2.0)
                elif index % 2 == 1:
                    self._poly(x0 + 8, yy, x0 + Wc - 8, yy + LISTING_ROW_H - 2, 0, fill="#0f151c", outline="")
                cy = yy + LISTING_ROW_H / 2.0 - 1.0
                price_text = _fit(str(row.get("price") or "—"), 14)
                icon = self._currency_photo(row.get("currency") or "")
                if icon is not None:
                    self.canvas.create_image(self._p(x0 + 14), self._p(cy), anchor="w", image=icon, tags=("ui",))
                    price_x = x0 + 33.0
                else:
                    price_x = x0 + 14.0
                self._text(price_x, cy, price_text, FONT_FAMILY, 11.5, FG_TEXT, anchor="w", weight="semibold")
                when = _fit(format_indexed(row.get("indexed"), self._language), 13)
                seller = _fit(str(row.get("seller") or "—"), 19)
                if is_tablet:
                    self._text(x0 + 160.0, cy, when, FONT_FAMILY, 11.5, MUTED_FG, anchor="w")
                    self._text(x0 + 300.0, cy, seller, FONT_FAMILY, 11.5, BODY_FG, anchor="w")
                else:
                    ilvl = row.get("ilvl")
                    self._text(x0 + 154.0, cy, "—" if ilvl in (None, "") else str(ilvl), FONT_FAMILY, 11.5, BODY_FG, anchor="w")
                    self._text(x0 + 208.0, cy, when, FONT_FAMILY, 11.5, MUTED_FG, anchor="w")
                    self._text(x0 + 330.0, cy, seller, FONT_FAMILY, 11.5, BODY_FG, anchor="w")
                self._region(x0 + 8, yy, x0 + Wc - 8, yy + LISTING_ROW_H - 2, lambda i=index: self._select_listing(i))

        self._line(x0 + 12, footer_top, x0 + Wc - 12, footer_top, C_SEP, 1.0)
        if rows:
            total = int(getattr(self._result, "total", 0) or 0) if self._result is not None else 0
            total = max(total, len(rows))
            shown_count = min(len(rows), max_visible)
            if self._searching:
                shown_text = (f"Показано {shown_count} из {total} · догружаю…" if ru else f"Shown {shown_count} of {total} · loading…")
            else:
                shown_text = (f"Показано {shown_count} из {total}" if ru else f"Shown {shown_count} of {total}")
            self._text(x0 + 14.0, footer_top + LISTING_FOOTER_H / 2.0, _fit(shown_text, 34), FONT_FAMILY, 11.5, MUTED_FG, anchor="w")

        btn_w = 108.0
        bx1 = x0 + Wc - 14.0
        bx0 = bx1 - btn_w
        by1 = H - 9.0
        by0 = by1 - 28.0
        url = self._current_search_url()
        disabled = not url
        self._poly(bx0, by0, bx1, by1, 4, fill="#0c0f14" if disabled else C_DARK,
                   outline=C_CARD_LINE if disabled else C_GOLD, width=1.1)
        self._text((bx0 + bx1) / 2.0, (by0 + by1) / 2.0,
                   "Открыть поиск" if ru else "Open search", FONT_FAMILY, 11.5,
                   "#6b625a" if disabled else FG_TEXT, anchor="center")
        if not disabled:
            self._region(bx0, by0, bx1, by1, self._open_result_search)

    def _draw_preview_column(self) -> None:
        x0 = BOTTOM_PAD + LISTING_COL_W + 1.0
        Wp = PREVIEW_COL_W
        top = getattr(self, "_bottom_top", PIPELINE_H)
        H = self._h_logical
        ru = self._language == "ru"
        self._text(x0 + Wp / 2.0, top + 12, "Предмет лота" if ru else "Listing item",
                   FONT_FAMILY, 14, NAME_FG, anchor="n", weight="bold")
        self._text(x0 + Wp / 2.0, top + 36, "Показывается без отдельного окна" if ru else "Shown inline",
                   FONT_FAMILY, 10.5, "#8d8374", anchor="n")
        self._line(x0 + 12, top + 62, x0 + Wp - 12, top + 62, C_SEP, 1.0)

        rows = self._sorted_rows()
        row = None
        if rows:
            idx = self._selected_listing
            if idx is None or idx < 0 or idx >= len(rows):
                idx = 0
            row = rows[idx]

        inner_x = x0 + 14.0
        inner_w = Wp - 28.0
        body_top = top + 76.0
        body_bottom = H - 14.0

        if row is None:
            if self._searching:
                text = "Превью появится после загрузки первой строки лотов." if ru else "Preview will appear after the first listing loads."
            elif self._result is not None:
                text = "Нет лотов для превью. Измените фильтры и повторите поиск." if ru else "No listings to preview. Adjust filters and search again."
            else:
                text = "Здесь появится предмет выбранного лота." if ru else "The selected listing item will appear here."
            self._text(x0 + Wp / 2.0, (body_top + body_bottom) / 2.0, text, FONT_FAMILY, 11.5, MUTED_FG,
                       anchor="center", width=inner_w)
            return

        preview = row.get("preview") if isinstance(row.get("preview"), dict) else {}
        rarity = str(preview.get("rarity") or "rare").lower()
        rarity_labels = {
            "normal": ("Обычный", "Normal"),
            "magic": ("Волшебный", "Magic"),
            "rare": ("Редкий", "Rare"),
            "unique": ("Уникальный", "Unique"),
        }
        rarity_pair = rarity_labels.get(rarity, ("Редкий", "Rare"))
        y = body_top
        self._text(inner_x, y, rarity_pair[0] if ru else rarity_pair[1], FONT_FAMILY, 10, "#c9a35a")
        y += 16.0
        name_value = str(preview.get("name") or preview.get("base") or row.get("price") or "Item")
        name_color = _RARITY_COLORS.get(rarity, "#d6b470")
        self._text(inner_x, y, _fit(name_value, 28), FONT_FAMILY, 14, name_color, weight="bold")
        y += 21.0
        base = str(preview.get("base") or "")
        if base and base != preview.get("name"):
            self._text(x0 + Wp - 14.0, y, _fit(base, 34), FONT_FAMILY, 11, MUTED_FG, anchor="ne")
            y += 18.0

        stats = preview.get("stats") if isinstance(preview.get("stats"), list) else []
        stat_rows: list[tuple[str, str]] = []
        for stat in stats:
            if isinstance(stat, dict):
                label = str(stat.get("label") or "").strip()
                value = str(stat.get("value") or "").strip()
            elif isinstance(stat, (list, tuple)) and len(stat) >= 2:
                label, value = str(stat[0]).strip(), str(stat[1]).strip()
            else:
                continue
            if label and value:
                stat_rows.append((label, value))
        sockets = preview.get("sockets") if isinstance(preview.get("sockets"), list) else []
        socket_items = [socket for socket in sockets if isinstance(socket, dict)]
        if stat_rows or socket_items:
            y += 2.0
            for label, value in stat_rows:
                self._text(inner_x, y, _fit(label, 24), FONT_FAMILY, 11, MUTED_FG)
                self._text(x0 + Wp - 14.0, y, _fit(value, 14), FONT_FAMILY, 11.5, "#f7e8c5",
                           anchor="ne", weight="semibold")
                y += 16.0
            if socket_items:
                self._text(inner_x, y, "Гнёзда" if ru else "Sockets", FONT_FAMILY, 11, MUTED_FG)
                count = len(socket_items)
                cy = y + 6.5
                for idx, socket in enumerate(socket_items):
                    cx = x0 + Wp - 19.0 - (count - 1 - idx) * 14.0
                    filled = bool(socket.get("filled"))
                    self.canvas.create_oval(
                        self._p(cx - 4.5), self._p(cy - 4.5),
                        self._p(cx + 4.5), self._p(cy + 4.5),
                        fill=C_GOLD_BRIGHT if filled else C_DARK,
                        outline=C_GOLD,
                        width=max(1, self._p(1.2)),
                        tags=("ui",),
                    )
                y += 16.0
            y += 4.0
            self._line(inner_x, y, x0 + Wp - 14.0, y, C_SEP, 1.0)
            y += 6.0

        mods = preview.get("mods") if isinstance(preview.get("mods"), list) else []
        if mods:
            explicit_color = "#8888ff" if rarity == "magic" else ("#ffffff" if rarity in ("rare", "unique") else BODY_FG)
            color_map = {
                "enchant": "#b4b4ff",
                "implicit": "#a3a3a3",
                "rune": "#a3a3a3",
                "fractured": "#a29162",
                "desecrated": "#c25d38",
            }
            available = body_bottom - y - 60.0
            max_lines = max(2, min(10, int(available // 17.0)))
            display_lines: list[tuple[str, str, bool]] = []
            for mod in mods:
                if not isinstance(mod, dict):
                    continue
                text = str(mod.get("text") or "").strip()
                if not text:
                    continue
                kind = str(mod.get("type") or "explicit")
                if kind == "status":
                    color = "#c25d38" if "Оскверн" in text else MUTED_FG
                else:
                    color = color_map.get(kind, explicit_color)
                parts = [part.strip() for part in text.replace("\r\n", "\n").replace("\r", "\n").split("\n") if part.strip()]
                for part in parts:
                    is_rune = kind == "rune"
                    display_lines.append((_fit(part, 35 if is_rune else 38), color, is_rune))
            lines = display_lines[:max_lines]
            if len(display_lines) > max_lines and lines:
                lines = lines[: max_lines - 1] + [("…", MUTED_FG, False)]
            y += 4.0
            for text, color, is_rune in lines:
                if is_rune:
                    cx = inner_x + 3.5
                    cy = y + 6.5
                    self.canvas.create_oval(
                        self._p(cx - 3.0), self._p(cy - 3.0),
                        self._p(cx + 3.0), self._p(cy + 3.0),
                        fill=C_GOLD_BRIGHT,
                        outline=C_GOLD,
                        width=max(1, self._p(1.0)),
                        tags=("ui",),
                    )
                    self._text(inner_x + 12.0, y, text, FONT_FAMILY, 11, color)
                else:
                    self._text(inner_x, y, text, FONT_FAMILY, 11, color)
                y += 17.0
            y += 4.0
            self._line(inner_x, y, x0 + Wp - 14.0, y, C_SEP, 1.0)
            y += 8.0
        else:
            self._text(inner_x, y, "Без модов" if ru else "No mods", FONT_FAMILY, 11, MUTED_FG)
            y += 20.0
            self._line(inner_x, y, x0 + Wp - 14.0, y, C_SEP, 1.0)
            y += 8.0

        price_text = str(preview.get("price") or row.get("price") or "—")
        if y + 20.0 < body_bottom:
            self._text(inner_x, y, _fit(price_text, 22), FONT_FAMILY, 16, "#f7e8c5", weight="semibold")
            y += 21.0
            seller = str(preview.get("seller") or row.get("seller") or "—")
            when = format_indexed(preview.get("indexed") or row.get("indexed"), self._language)
            self._text(inner_x, y, _fit(f"{seller} · {when}", 36), FONT_FAMILY, 10.5, MUTED_FG)
            y += 15.0

    def _copy_to_clipboard(self, text: str, label: str = "") -> None:
        value = str(text or "").strip()
        if not value:
            return
        try:
            self.window.clipboard_clear()
            self.window.clipboard_append(value)
            self.window.update_idletasks()
        except Exception:
            pass
        self._toast_text = label or ("Скопировано" if self._language == "ru" else "Copied")
        if self._toast_job is not None:
            try:
                self.window.after_cancel(self._toast_job)
            except Exception:
                pass
        try:
            self._toast_job = self.window.after(1800, self._clear_toast)
        except Exception:
            self._toast_job = None
        self._render()

    def _clear_toast(self) -> None:
        self._toast_job = None
        self._toast_text = ""
        if not getattr(self, "_closed", False):
            self._render()

    def _fit_width(self, text: str, max_w: float, size: float = 15.5, weight: str = "bold") -> str:
        value = str(text or "")
        if self._text_width(value, size, weight) <= max_w:
            return value
        lo, hi = 0, len(value)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            candidate = (value[:mid].rstrip() + "…") if mid > 0 else "…"
            if self._text_width(candidate, size, weight) <= max_w:
                lo = mid
            else:
                hi = mid - 1
        if lo <= 0:
            return "…"
        return value[:lo].rstrip() + "…"

    def _draw_header(self) -> None:
        top = PIPELINE_H
        raw = str(self._title or "").strip()
        left_text, right_text = raw, ""
        if " · " in raw:
            left_text, right_text = raw.split(" · ", 1)
        inner_w = MODS_COL_W - 32.0
        if right_text:
            left_w = self._text_width(left_text, 15.5, "bold")
            right_w = self._text_width(right_text, 15.5, "bold")
            if left_w + right_w + 18.0 > inner_w:
                max_right = max(60.0, inner_w - 18.0 - min(left_w, inner_w * 0.45))
                right_text = self._fit_width(right_text, max_right)
                left_w = self._text_width(left_text, 15.5, "bold")
                right_w = self._text_width(right_text, 15.5, "bold")
                max_left = max(40.0, inner_w - 18.0 - right_w)
                if left_w > max_left:
                    left_text = self._fit_width(left_text, max_left)
            self._text(16, top + 15, left_text, FONT_FAMILY, 15.5, NAME_FG, weight="bold")
            self._text(MODS_COL_W - 16, top + 15, right_text, FONT_FAMILY, 15.5, NAME_FG, weight="bold", anchor="ne")
        else:
            self._text(16, top + 15, self._fit_width(left_text, inner_w), FONT_FAMILY, 15.5, NAME_FG, weight="bold")
        self._line(14, top + HEADER_H - 4, MODS_COL_W - 14, top + HEADER_H - 4, C_SEP, 1.0)

    def _rarity_label(self) -> str:
        labels = {
            "normal": ("Обычный", "Normal"),
            "magic": ("Волшебный", "Magic"),
            "rare": ("Редкий", "Rare"),
            "unique": ("Уникальный", "Unique"),
            "currency": ("Валюта", "Currency"),
        }
        pair = labels.get(self._meta["rarity"], labels["rare"])
        return pair[0] if self._language == "ru" else pair[1]

    def _cycle_rarity(self) -> None:
        if self._meta.get("rarity") == "currency":
            return
        order = ("normal", "magic", "rare", "unique")
        index = order.index(self._meta["rarity"]) if self._meta["rarity"] in order else 2
        self._meta["rarity"] = order[(index + 1) % len(order)]
        self._render()
        self._schedule_auto_search()

    def _close_rarity_popup(self) -> None:
        popup = getattr(self, "_rarity_popup", None)
        self._rarity_popup = None
        self._rarity_popup_canvas = None
        if popup is not None:
            try:
                popup.destroy()
            except Exception:
                pass

    def _open_rarity_menu(self) -> None:
        if self._meta.get("rarity") == "currency":
            return
        if getattr(self, "_rarity_popup", None) is not None:
            self._close_rarity_popup()
            return
        rect = getattr(self, "_rarity_rect", None) or (150.8, PIPELINE_H + HEADER_H + 20.0, 266.8, PIPELINE_H + HEADER_H + 48.0)
        labels = (
            ("normal", "Обычный" if self._language == "ru" else "Normal"),
            ("magic", "Волшебный" if self._language == "ru" else "Magic"),
            ("rare", "Редкий" if self._language == "ru" else "Rare"),
            ("unique", "Уникальный" if self._language == "ru" else "Unique"),
        )
        current = self._meta.get("rarity") or "rare"
        row_h = 27.0
        pad = 5.0
        width = max(150.0, float(rect[2]) - float(rect[0]))
        height = pad * 2.0 + row_h * len(labels)
        cw = self._p(width)
        ch = self._p(height)
        x = y = 0
        try:
            x = self.window.winfo_rootx() + self._p(rect[0])
            y = self.window.winfo_rooty() + self._p(rect[3]) + self._p(2)
            vx = self.window.winfo_vrootx()
            vy = self.window.winfo_vrooty()
            vw = self.window.winfo_vrootwidth() or self.window.winfo_screenwidth()
            vh = self.window.winfo_vrootheight() or self.window.winfo_screenheight()
            if y + ch > vy + vh - 8:
                y = self.window.winfo_rooty() + self._p(rect[1]) - ch - self._p(2)
            x = max(vx + 8, min(x, vx + vw - cw - 8))
            y = max(vy + 8, min(y, vy + vh - ch - 8))
        except Exception:
            pass
        try:
            popup = self._tk.Toplevel(self.window)
            popup.withdraw()
            popup.overrideredirect(True)
            popup.configure(bg=BG_KEY)
            try:
                popup.attributes("-topmost", True)
            except Exception:
                pass
            try:
                popup.attributes("-transparentcolor", BG_KEY)
            except Exception:
                pass
            canvas = self._tk.Canvas(popup, width=cw, height=ch, bg=BG_KEY, highlightthickness=0, bd=0)
            canvas.pack()
        except Exception:
            return

        rows = []
        for idx, (key, label) in enumerate(labels):
            ry0 = pad + idx * row_h
            rows.append((key, label, ry0, ry0 + row_h))
        state = {"hover": None}

        def poly(x0, y0, x1, y1, cut, fill="", outline="", border=1.0):
            pts = (
                (x0 + cut, y0), (x1 - cut, y0), (x1, y0 + cut), (x1, y1 - cut),
                (x1 - cut, y1), (x0 + cut, y1), (x0, y1 - cut), (x0, y0 + cut),
            )
            flat = []
            for px, py in pts:
                flat.extend((self._p(px), self._p(py)))
            canvas.create_polygon(
                *flat, fill=fill, outline=outline,
                width=max(1, self._p(border)) if outline else 0,
            )

        def redraw() -> None:
            canvas.delete("all")
            poly(0.5, 0.5, width - 0.5, height - 0.5, 6, fill=BG_PANEL, outline="#ab8650", border=1.4)
            poly(4, 4, width - 4, height - 4, 4, fill="", outline="#54442a", border=1.0)
            for idx, (key, label, ry0, ry1) in enumerate(rows):
                active = key == current
                hovered = idx == state["hover"]
                rx0, rx1 = pad, width - pad
                if active or hovered:
                    poly(rx0, ry0 + 1, rx1, ry1 - 1, 3,
                         fill="#1b170f" if active else "#11161d",
                         outline="#6b5735", border=1.0)
                color = C_GOLD_BRIGHT if active else (FG_TEXT if hovered else BODY_FG)
                canvas.create_text(
                    self._p(rx0 + 10), self._p((ry0 + ry1) / 2.0),
                    text=label, anchor="w",
                    font=self._font_spec(11.5, "semibold" if active else "normal"),
                    fill=color,
                )
                if active:
                    cx = rx1 - 13.0
                    cy = (ry0 + ry1) / 2.0
                    canvas.create_line(
                        self._p(cx - 3.0), self._p(cy + 0.4),
                        self._p(cx - 0.8), self._p(cy + 2.8),
                        fill=C_GOLD_BRIGHT, width=max(1, self._p(1.6)),
                    )
                    canvas.create_line(
                        self._p(cx - 0.8), self._p(cy + 2.8),
                        self._p(cx + 3.2), self._p(cy - 2.6),
                        fill=C_GOLD_BRIGHT, width=max(1, self._p(1.6)),
                    )

        def row_index(event):
            try:
                ly = event.y / self._scale
            except Exception:
                return None
            idx = int((ly - pad) // row_h)
            return idx if 0 <= idx < len(rows) else None

        def on_motion(event) -> None:
            idx = row_index(event)
            if idx != state["hover"]:
                state["hover"] = idx
                redraw()

        def on_leave(_event) -> None:
            if state["hover"] is not None:
                state["hover"] = None
                redraw()

        def on_click(event) -> None:
            idx = row_index(event)
            if idx is None:
                return
            key = rows[idx][0]
            self._close_rarity_popup()
            self._set_rarity(key)

        canvas.bind("<Motion>", on_motion)
        canvas.bind("<Leave>", on_leave)
        canvas.bind("<ButtonPress-1>", on_click)
        try:
            popup.bind("<Escape>", lambda _e: self._close_rarity_popup())
        except Exception:
            pass
        redraw()
        try:
            popup.geometry(f"{cw}x{ch}+{int(x)}+{int(y)}")
            popup.deiconify()
            popup.lift()
        except Exception:
            pass
        self._rarity_popup = popup
        self._rarity_popup_canvas = canvas

    def _set_rarity(self, key: str) -> None:
        self._close_rarity_popup()
        if self._meta.get("rarity") == "currency":
            return
        if key not in ("normal", "magic", "rare", "unique"):
            return
        if self._meta.get("rarity") == key:
            return
        self._meta["rarity"] = key
        self._render()
        self._schedule_auto_search()

    def _toggle_corrupted(self) -> None:
        self._meta["corrupted"] = not bool(self._meta["corrupted"])
        self._render()
        self._schedule_auto_search()

    def _toggle_base(self) -> None:
        if (
            getattr(self, "_is_tablet", False)
            or getattr(self, "_is_currency", False)
            or self._meta.get("rarity") == "currency"
        ):
            # Для плиток и валюты поиск всегда идёт по выбранной базе.
            return
        self._meta["base"] = not bool(self._meta.get("base", False))
        self._render()
        self._schedule_auto_search()

    def _toggle_unidentified(self) -> None:
        self._meta["unidentified"] = not bool(self._meta.get("unidentified", False))
        self._render()
        self._schedule_auto_search()

    def _draw_meta_toggle(
        self,
        label: str,
        label_x: float,
        label_y: float,
        x: float,
        y: float,
        w: float,
        h: float,
        on: bool,
        callback,
        ru: bool,
    ) -> None:
        self._text(label_x, label_y, label, FONT_FAMILY, 11, MUTED_FG, anchor="center", weight="bold")
        self._poly(x, y, x + w, y + h, 3, fill="#33260f" if on else C_DARK,
                   outline=C_GOLD_BRIGHT if on else C_CARD_LINE, width=1.1)
        label_text = ("Да" if on else "Нет") if ru else ("Yes" if on else "No")
        text_w = self._text_width(label_text, 12)
        start_x = x + (w - (24.0 + 6.0 + text_w)) / 2.0
        tx, ty = start_x, y + 7
        self._poly(tx, ty, tx + 24, ty + 14, 6, fill="#3a2d17" if on else "#0b0f14",
                   outline=C_GOLD if on else "#4a3f28", width=1.0)
        kx = tx + (12 if on else 2)
        self._poly(kx, ty + 2, kx + 8, ty + 12, 3, fill=C_GOLD_BRIGHT if on else "#8d8374", outline="")
        self._text(start_x + 30.0, y + h / 2, label_text, FONT_FAMILY, 12, BODY_FG, anchor="w")
        self._region(x, y, x + w, y + h, callback)

    def _make_meta_entry(self, x: float, y: float, variable, size: float = 13.5, width: float = 104) -> None:
        entry = self._tk.Entry(
            self.canvas,
            textvariable=variable,
            font=self._font_spec(size, "semibold"),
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
        entry.bind("<MouseWheel>", lambda _e, v=variable: self._wheel_adjust_variable(v, _e))
        self._entries.append(entry)
        self.canvas.create_window(
            self._p(x), self._p(y), anchor="nw", window=entry,
            width=self._p(width), height=self._p(28), tags=("ui",),
        )

    def _meta_positions(self) -> dict[str, tuple[float, float, float]]:
        """Координаты (x, ширина, центр) видимых мета-полей в верхней строке окна."""
        is_tablet = bool(getattr(self, "_is_tablet", False))
        is_currency = bool(getattr(self, "_is_currency", False)) or self._meta.get("rarity") == "currency"
        keys: list[str] = []
        if not is_tablet:
            keys.append("level")
        keys.append("rarity")
        keys.append("corrupted")
        if not is_tablet and not is_currency:
            keys.extend(("base", "sockets"))
        keys.append("unidentified")
        available = MODS_COL_W - 28.0
        total = sum(META_FIELD_WIDTHS[key] for key in keys)
        gap = (available - total) / (len(keys) - 1) if len(keys) > 1 else 0.0
        x = 14.0
        positions: dict[str, tuple[float, float, float]] = {}
        for key in keys:
            width = META_FIELD_WIDTHS[key]
            positions[key] = (x, width, x + width / 2.0)
            x += width + gap
        return positions

    def _draw_meta(self) -> None:
        y0 = PIPELINE_H + HEADER_H
        label_y = y0 + 8
        field_y = y0 + 20
        ru = self._language == "ru"
        pos = self._meta_positions()

        if "level" in pos:
            x, width, cx = pos["level"]
            self._text(cx, label_y, "Уровень" if ru else "Level", FONT_FAMILY, 11, MUTED_FG, anchor="center", weight="bold")
            self._make_meta_entry(x, field_y, self._level_var, size=13.5, width=width)

        x, rar_w, cx = pos["rarity"]
        self._text(cx, label_y, "Редкость" if ru else "Rarity", FONT_FAMILY, 11, MUTED_FG, anchor="center", weight="bold")
        self._rarity_rect = (x, field_y, x + rar_w, field_y + 28)
        self._poly(x, field_y, x + rar_w, field_y + 28, 3, fill=C_DARK, outline=C_CARD_LINE, width=1.1)
        self._text(x + rar_w / 2.0 - 5, field_y + 14, self._rarity_label(), FONT_FAMILY, 13, FG_TEXT, anchor="center")
        self._text(x + rar_w - 9, field_y + 14, "▾", FONT_FAMILY, 11, MUTED_FG, anchor="e")
        self._region(x, field_y, x + rar_w, field_y + 28, self._open_rarity_menu)

        x, width, cx = pos["corrupted"]
        self._draw_meta_toggle(
            "Осквернён" if ru else "Corrupted", cx, label_y, x, field_y, width, 28,
            bool(self._meta.get("corrupted", False)), self._toggle_corrupted, ru,
        )

        # Для плиток и валюты поиск всегда идёт по выбранной базе — переключатель «База» скрыт,
        # как и фильтр гнёзд (у плиток и валюты гнёзд не бывает).
        if "base" in pos:
            x, width, cx = pos["base"]
            self._draw_meta_toggle(
                "База" if ru else "Base", cx, label_y, x, field_y, width, 28,
                bool(self._meta.get("base", False)), self._toggle_base, ru,
            )
        if "sockets" in pos:
            x, width, cx = pos["sockets"]
            self._text(cx, label_y, "Гнёзда" if ru else "Sockets", FONT_FAMILY, 11, MUTED_FG, anchor="center", weight="bold")
            self._make_meta_entry(x, field_y, self._sockets_var, size=13.5, width=width)

        x, width, cx = pos["unidentified"]
        self._draw_meta_toggle(
            "Неопознан" if ru else "Unidentified", cx, label_y, x, field_y, width, 28,
            bool(self._meta.get("unidentified", False)), self._toggle_unidentified, ru,
        )
        hy = y0 + META_H
        if self._has_weapon:
            hy = self._draw_weapon_row(hy, ru)
        if getattr(self, "_is_trial", False):
            self._text(TRIAL_NAME_X, hy + 12, "Предмет" if ru else "Item", FONT_FAMILY, 10, MUTED_FG, weight="semibold")
            self._text(TRIAL_BASE_X, hy + 12, "База" if ru else "Base", FONT_FAMILY, 10, MUTED_FG, weight="semibold")
            self._text(TRIAL_PRICE_RIGHT, hy + 12, "Цена" if ru else "Price", FONT_FAMILY, 10, MUTED_FG, anchor="e", weight="semibold")
            self._line(12, hy + TABLE_HEAD_H - 1, MODS_COL_W - 12, hy + TABLE_HEAD_H - 1, C_SEP, 1.0)

    def _draw_weapon_row(self, top: float, ru: bool) -> float:
        self._line(14, top + 1, MODS_COL_W - 14, top + 1, C_SEP, 1.0)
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
            self._make_meta_entry(x, top + 19, self._dps_vars[key], size=12.5)
        return top + DPS_ROW_H

    def _subtitle_placeholder(self) -> str:
        return "Прайс-чек модов" if self._language == "ru" else "Mod price check"

    def _draw_trial_rows(self) -> None:
        rows_top = self._rows_top
        area_h = self._rows_area_h
        scroll = min(self._scroll, self._scroll_max)
        ru = self._language == "ru"
        entries = self._trial_layout_geometry()
        if not entries:
            self._text(
                MODS_COL_W / 2, rows_top + area_h / 2,
                ("Нет данных" if ru else "No data"),
                FONT_FAMILY, 13, MUTED_FG, anchor="center",
            )
            return
        bottom = scroll + area_h + 0.5
        row_index = 0
        for top, height, group, row in entries:
            if top + height < scroll:
                continue
            if top >= bottom:
                break
            y0 = rows_top + top - scroll
            y1 = y0 + height
            if row is None:
                self._text(14, y0 + height / 2.0, str(group), FONT_FAMILY, 9.5, MUTED_FG, anchor="w", weight="semibold")
                continue
            if y0 < rows_top - 0.5 or y1 > rows_top + area_h + 0.5:
                continue
            if row_index % 2 == 1:
                self._poly(12, y0, MODS_COL_W - 12, y1, 0, fill="#0f1319", outline="", width=0)
            self._line(12, y1, MODS_COL_W - 12, y1, "#272219", 1.0)
            mid = (y0 + y1) / 2.0
            name = str(row.get("name") or "")
            base = str(row.get("base") or "")
            self._text(TRIAL_NAME_X, mid, self._fit_width(name, 176, 11.0, "normal"), FONT_FAMILY, 11.0, FG_TEXT, anchor="w")
            if base:
                self._text(TRIAL_BASE_X, mid, self._fit_width(base, 104, 10.0, "normal"), FONT_FAMILY, 10.0, MUTED_FG, anchor="w")
            price = str(row.get("price") or "").strip()
            found = bool(row.get("found")) or bool(price)
            if not price:
                price = "…" if getattr(self, "_trial_searching", False) else "—"
            self._text(
                TRIAL_PRICE_RIGHT,
                mid,
                self._fit_width(price, 150, 11.0, "semibold" if found else "normal"),
                FONT_FAMILY,
                11.0,
                FG_TEXT if found else MUTED_FG,
                anchor="e",
                weight="semibold" if found else "normal",
            )
            row_index += 1

    def _draw_centered_title(self, x0: float, x1: float, cy: float, title: str, count: int) -> None:
        text = str(title).upper()
        title_w = self._text_width(text, 10, "semibold")
        count_text = str(count)
        count_w = max(20.0, self._text_width(count_text, 10, "semibold") + 12.0)
        diamond = 7.0
        gap = 7.0
        total = diamond + gap + title_w + gap + count_w
        start = (x0 + x1) / 2.0 - total / 2.0
        cx = start + diamond / 2.0
        self.canvas.create_polygon(
            self._p(cx), self._p(cy - 4.0),
            self._p(cx + 4.0), self._p(cy),
            self._p(cx), self._p(cy + 4.0),
            self._p(cx - 4.0), self._p(cy),
            fill=C_GOLD, outline="", tags=("ui",),
        )
        tx = start + diamond + gap
        self._text(tx, cy, text, FONT_FAMILY, 10, MUTED_FG, anchor="w", weight="semibold")
        chip_x0 = tx + title_w + gap
        self._poly(chip_x0, cy - 8.0, chip_x0 + count_w, cy + 8.0, 3, fill=C_DARK, outline=C_CARD_LINE, width=1.0)
        self._text(chip_x0 + count_w / 2.0, cy, count_text, FONT_FAMILY, 10, BODY_FG, anchor="center", weight="semibold")

    def _draw_clear_link(self, x1: float, cy: float, col_key: str, enabled: bool) -> None:
        label = "снять" if self._language == "ru" else "clear"
        label_w = self._text_width(label, 11)
        color = "#8d8374" if enabled else "#5a524a"
        self._text(x1 - 10.0, cy, label, FONT_FAMILY, 11, color, anchor="e")
        if enabled:
            self._region(x1 - 16.0 - label_w, cy - 11.0, x1 - 6.0, cy + 11.0,
                         lambda key=col_key: self._clear_column(key))

    def _clear_column(self, col_key: str) -> None:
        changed = False
        for option in getattr(self, "_options", None) or []:
            if self._option_column(option) != col_key:
                continue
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

    def _draw_other_section(self) -> None:
        rows = getattr(self, "_other_geom", None) or []
        head_top = getattr(self, "_other_head_top", None)
        if not rows or head_top is None:
            return
        ru = self._language == "ru"
        x0 = OTHER_COL_X
        x1 = x0 + OTHER_COL_W
        cy = head_top + OTHER_HEAD_H / 2.0
        matched_count = sum(1 for _t, _h, o, _i in rows if o.matched)
        self._draw_centered_title(x0, x1, cy, "Прочие моды" if ru else "Other mods", matched_count)
        self._draw_clear_link(
            x1, cy, "other",
            any(bool(o.matched and o.selected) for _t, _h, o, _i in rows),
        )
        card_top = head_top + OTHER_HEAD_H
        card_bottom = card_top + self._other_content_h
        self._poly(x0, card_top, x1, card_bottom, 0, fill="#0e1218", outline="#241e15", width=1.0)
        for row_pos, (top_off, height, option, index) in enumerate(rows):
            self._draw_row(
                card_top + top_off, card_top + top_off + height, option, index,
                x0=x0, x1=x1, row_index=row_pos,
            )

    def _draw_affix_columns(self) -> None:
        ru = self._language == "ru"
        parts = self._partition_options()
        scroll = min(self._scroll, self._scroll_max)
        top = self._columns_top
        rows_top = self._rows_top
        view_bottom = rows_top + self._rows_area_h
        for col_key, x0 in (("prefix", PREFIX_COL_X), ("suffix", SUFFIX_COL_X)):
            x1 = x0 + AFFIX_COL_W
            self._poly(x0, top, x1, view_bottom, 0, fill="#0e1218", outline="#241e15", width=1.0)
            self._poly(x0, top, x1, top + COL_HEAD_H, 0, fill="#121721", outline="")
            self._line(x0, top + COL_HEAD_H, x1, top + COL_HEAD_H, C_SEP, 1.0)
            items = parts[col_key]
            title = ("Префиксы" if col_key == "prefix" else "Суффиксы") if ru else (
                "Prefixes" if col_key == "prefix" else "Suffixes"
            )
            matched_count = sum(1 for _i, o in items if o.matched)
            self._draw_centered_title(x0, x1, top + COL_HEAD_H / 2.0, title, matched_count)
            self._draw_clear_link(
                x1, top + COL_HEAD_H / 2.0, col_key,
                any(bool(o.matched and o.selected) for _i, o in items),
            )

            head_y = top + COL_HEAD_H
            metrics = self._row_metrics(AFFIX_COL_W)
            head_cy = head_y + COL_TABLE_HEAD_H / 2.0
            self._text(x0 + metrics["text_x"], head_cy, "Модификатор" if ru else "Modifier",
                       FONT_FAMILY, 10, "#8d8374", anchor="w", weight="semibold")
            self._text(x0 + metrics["min_cx"], head_cy, "от" if ru else "from",
                       FONT_FAMILY, 10, "#8d8374", anchor="center", weight="semibold")
            self._text(x0 + metrics["max_cx"], head_cy, "до" if ru else "to",
                       FONT_FAMILY, 10, "#8d8374", anchor="center", weight="semibold")
            self._text(x0 + metrics["frac_cx"], head_cy, "Раск." if ru else "Fract.",
                       FONT_FAMILY, 10, "#8d8374", anchor="center", weight="semibold")
            self._line(x0 + 1.0, head_y + COL_TABLE_HEAD_H - 1.0, x1 - 1.0, head_y + COL_TABLE_HEAD_H - 1.0, C_SEP, 1.0)

            rows, _total = self._rows_for_items(items)
            for row_pos, (top_off, height, option, index) in enumerate(rows):
                y0 = rows_top + top_off - scroll
                y1 = y0 + height
                if y1 < rows_top - 0.5:
                    continue
                if y0 > rows_top + self._rows_area_h + 0.5:
                    break
                if y0 < rows_top - 0.5 or y1 > view_bottom + 0.5:
                    continue
                self._draw_row(y0, y1, option, index, x0=x0, x1=x1, row_index=row_pos)

    def _draw_rows(self) -> None:
        if getattr(self, "_is_trial", False):
            self._draw_trial_rows()
            return
        self._draw_other_section()
        self._draw_affix_columns()
        if not self._options:
            self._text(
                MODS_COL_W / 2.0, self._rows_top + self._rows_area_h / 2.0,
                ("Модов не найдено" if self._language == "ru" else "No mods found"),
                FONT_FAMILY, 13, MUTED_FG, anchor="center",
            )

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

    def _draw_row(
        self,
        y0,
        y1,
        option: ModOption,
        index: int,
        x0: float = SIDE_PAD,
        x1: float | None = None,
        row_index: int = 0,
    ) -> None:
        if x1 is None:
            x1 = MODS_COL_W - SIDE_PAD
        card_w = x1 - x0
        h = y1 - y0
        if h < 6 or card_w < 80:
            return
        metrics = self._row_metrics(card_w)
        matched = bool(option.matched)
        selected = bool(option.selected)
        ready = matched and selected
        if row_index % 2 == 1:
            self._poly(x0 + 1.0, y0, x1 - 1.0, y1, 0, fill="#0f1319", outline="", width=0)
        self._line(x0 + 1.0, y1, x1 - 1.0, y1, "#272219", 1.0)

        text_x = x0 + metrics["text_x"]
        view_w = metrics["text_w"]
        stat_top = y0 + ROW_PY
        option_min_vars = self._min_vars[index] if index < len(self._min_vars) else []
        option_max_vars = self._max_vars[index] if index < len(self._max_vars) else []
        first_center_y = stat_top + ROW_LINE_HEIGHT / 2.0
        multi_stat = len(option.stats) > 1
        for stat_index, stat in enumerate(option.stats):
            block_h = self._stat_block_height(stat)
            stat_checked = bool(ready and stat.matched and stat.selected)
            stat_clickable = bool(matched and stat.matched)
            _draw_checkbox(
                self,
                x0 + metrics["check_cx"],
                stat_top + ROW_LINE_HEIGHT / 2.0,
                stat_checked,
                stat_clickable,
            )
            full_text = str(stat.text or "—")
            full_w = self._text_width(full_text, 12.5)
            max_offset = max(0.0, full_w - view_w)
            offset = max(0.0, min(max_offset, float(self._hscroll.get(id(stat), 0.0))))
            if max_offset > 0.0:
                self._hscroll[id(stat)] = offset
                shown = self._visible_slice(full_text, offset, view_w, 12.5)
            else:
                shown = full_text
            self._text(
                text_x,
                stat_top + 2.0,
                shown,
                FONT_FAMILY,
                12.5,
                FG_TEXT if stat.matched else "#8b8578",
                anchor="nw",
            )

            center_y = stat_top + ROW_LINE_HEIGHT / 2.0
            min_var = option_min_vars[stat_index] if stat_index < len(option_min_vars) else None
            max_var = option_max_vars[stat_index] if stat_index < len(option_max_vars) else None
            allow_negative = _stat_allows_negative(stat)
            if stat_index < len(option_min_vars):
                self._make_entry(
                    x0 + metrics["min_x"], center_y, option_min_vars[stat_index],
                    stat.matched, allow_negative=allow_negative,
                )
            if stat_index < len(option_max_vars):
                self._make_entry(
                    x0 + metrics["max_x"], center_y, option_max_vars[stat_index],
                    stat.matched, allow_negative=allow_negative,
                )
            if PROP_RANGE_BARS_ENABLED and stat.matched and stat.value is not None:
                self._draw_range_bar(stat, min_var, max_var, stat_top)
            if stat_clickable:
                click_x1 = text_x + view_w
                if multi_stat:
                    self._region(
                        x0, stat_top, click_x1, stat_top + block_h,
                        lambda o=option, s=stat: self._toggle_stat(o, s),
                    )
                else:
                    self._region(
                        x0, stat_top, click_x1, stat_top + block_h,
                        self._make_toggle(option),
                    )
            stat_top += block_h

        meta = self._meta_text(option)
        if meta:
            self._text(text_x, stat_top, meta, FONT_FAMILY, 10.5, MUTED_FG)

        frac_cx = x0 + metrics["frac_cx"]
        fy0, fy1 = first_center_y - 11, first_center_y + 11
        on = bool(getattr(option, "fractured", False)) and matched
        _draw_checkbox(self, frac_cx, first_center_y, on, matched)
        if matched:
            self._region(frac_cx - 11, fy0, frac_cx + 11, fy1, lambda i=index: self._toggle_fractured(i))

    def _draw_range_bar(self, stat: ModStat, min_var, max_var, stat_top: float) -> None:
        if not PROP_RANGE_BARS_ENABLED:
            return
        domain = _stat_bar_domain(stat)
        if domain is None or not stat.matched:
            return
        low, high, step, digits = domain
        x0, x1 = PROP_TEXT_X, PROP_TEXT_RIGHT
        y0 = stat_top + ROW_LINE_HEIGHT + PROP_RANGE_GAP
        y1 = y0 + PROP_RANGE_H
        yc = (y0 + y1) / 2.0

        def var_text(variable) -> str:
            if variable is None:
                return ""
            try:
                return str(variable.get() or "").strip()
            except Exception:
                return ""

        min_text = var_text(min_var)
        max_text = var_text(max_var)
        min_value = parse_number(min_text)
        max_value = parse_number(max_text)
        left_value = low if min_value is None else min_value
        right_value = high if max_value is None else max_value
        left_value = max(low, min(high, left_value))
        right_value = max(low, min(high, right_value))
        if left_value > right_value:
            left_value = right_value
        span = high - low if high > low else 1.0
        left_x = x0 + (left_value - low) / span * (x1 - x0)
        right_x = x0 + (right_value - low) / span * (x1 - x0)

        # Дорожка в стиле окна: тёмная подложка со скошенными углами и золотой обводкой
        self._poly(x0, y0, x1, y1, 3, fill=C_DARK, outline=C_CARD_LINE, width=1.0)
        inset = 2.0
        fx0 = max(x0 + inset, left_x - 1.0)
        fx1 = min(x1 - inset, right_x + 1.0)
        if fx1 - fx0 >= 2.0:
            self._poly(fx0, y0 + inset, fx1, y1 - inset, 2, fill=C_RANGE_FILL, outline="", width=0)

        # Подписи текущих границ внутри бара (слева и справа)
        if min_text:
            color = C_RANGE_HANDLE_EDGE if left_x <= x0 + 10.0 else FG_TEXT
            self._text(x0 + 9.0, yc, min_text, FONT_FAMILY, 10.5, color, anchor="w")
        if max_text:
            color = C_RANGE_HANDLE_EDGE if right_x >= x1 - 10.0 else FG_TEXT
            self._text(x1 - 9.0, yc, max_text, FONT_FAMILY, 10.5, color, anchor="e")

        # Ручки-риски по краям выбранного диапазона
        for handle_x in (left_x, right_x):
            self._line(handle_x, y0 - 2.0, handle_x, y1 + 2.0, C_RANGE_HANDLE_EDGE, 4.5)
            self._line(handle_x, y0 - 2.0, handle_x, y1 + 2.0, C_RANGE_HANDLE, 2.5)

        self._range_bars.append({
            "stat": stat,
            "min_var": min_var,
            "max_var": max_var,
            "rect": (x0, y0, x1, y1),
            "track_x0": x0,
            "track_x1": x1,
            "left_x": left_x,
            "right_x": right_x,
            "low": low,
            "high": high,
            "step": step,
            "digits": digits,
        })

    def _range_bar_at(self, lx: float, ly: float):
        if not PROP_RANGE_BARS_ENABLED:
            return None
        pad_x = 5.0
        pad_y = 5.0
        for bar in reversed(getattr(self, "_range_bars", None) or []):
            x0, y0, x1, y1 = bar["rect"]
            if x0 - pad_x <= lx <= x1 + pad_x and y0 - pad_y <= ly <= y1 + pad_y:
                return bar
        return None

    def _range_apply_lx(self, lx: float) -> None:
        drag = getattr(self, "_range_drag", None)
        if drag is None:
            return
        x0, x1 = float(drag["track_x0"]), float(drag["track_x1"])
        lx = lx - float(drag.get("grab_dx", 0.0))
        ratio = (lx - x0) / (x1 - x0) if x1 > x0 else 0.0
        low, high = float(drag["low"]), float(drag["high"])
        step, digits = float(drag["step"]), int(drag["digits"])
        value = _bar_value_at(ratio, low, high, step)
        which = drag.get("which", "min")
        if which == "min":
            other = None
            if drag.get("max_var") is not None:
                other = parse_number(drag["max_var"].get())
            upper = high if other is None else other
            if value > upper:
                value = upper
        else:
            other = None
            if drag.get("min_var") is not None:
                other = parse_number(drag["min_var"].get())
            lower = low if other is None else other
            if value < lower:
                value = lower
        target = drag.get("min_var") if which == "min" else drag.get("max_var")
        if target is not None:
            at_extreme = value <= low + 1e-9 if which == "min" else value >= high - 1e-9
            text = "" if at_extreme else _format_bar_value(value, digits)
            target.set(text)
        self._render()

    def _hbar_at(self, lx: float, ly: float):
        for entry in reversed(self._hbars):
            x0, y0, x1, y1 = entry["rect"]
            if x0 <= lx <= x1 and y0 <= ly <= y1:
                return entry
        return None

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

    def _wheel_adjust_variable(self, variable, event, allow_negative: bool = False) -> str:
        """Меняет числовое значение поля колесиком мыши (вверх — +шаг, вниз — −шаг)."""
        delta = int(getattr(event, "delta", 0) or 0)
        if not delta:
            num = int(getattr(event, "num", 0) or 0)
            delta = 120 if num == 4 else (-120 if num == 5 else 0)
        if not delta:
            return "break"
        raw = str(variable.get() or "").strip().replace(",", ".")
        try:
            current = float(raw) if raw else 0.0
        except (TypeError, ValueError):
            current = 0.0
        step = 0.1 if ("." in raw or abs(current - round(current)) > 1e-9) else 1.0
        value = current + (step if delta > 0 else -step)
        if value < 0 and not allow_negative:
            value = 0.0
        if abs(value - round(value)) < 1e-9:
            variable.set(str(int(round(value))))
        else:
            variable.set(f"{value:.1f}".rstrip("0").rstrip("."))
        return "break"

    def _make_entry(self, x: float, center_y: float, variable, enabled: bool, allow_negative: bool = False) -> None:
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
        else:
            entry.bind(
                "<MouseWheel>",
                lambda _e, v=variable, neg=allow_negative: self._wheel_adjust_variable(v, _e, allow_negative=neg),
            )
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
        if kind_label and option.kind in ("desecrated", "implicit"):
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
        result = self._result
        if result is None:
            return ""
        if self._search_in_flight and not bool(getattr(result, "partial", False)):
            return ""
        return str(getattr(result, "search_url", "") or "")

    def _open_result_search(self) -> None:
        url = self._current_search_url()
        if url:
            self._open_search(url)

    def _result_lines(self) -> tuple[str, str]:
        result = self._result
        if result is None:
            return "", ""
        if self._search_in_flight and not bool(getattr(result, "partial", False)):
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
        # У плиток уровень предмета в поиске не участвует.
        if not getattr(self, "_is_tablet", False):
            raw_level = str(self._meta.get("level") or "").strip()
            if raw_level:
                try:
                    level = int(raw_level)
                except ValueError:
                    level = None
        is_currency = self._meta.get("rarity") == "currency"
        payload = {
            "level": level,
            "rarity": self._meta.get("rarity") or "rare",
            "corrupted": bool(self._meta.get("corrupted")),
            "base": True if (
                getattr(self, "_is_tablet", False)
                or getattr(self, "_is_currency", False)
                or is_currency
            ) else bool(self._meta.get("base", False)),
            "unidentified": bool(self._meta.get("unidentified", False)),
            "tablet": bool(getattr(self, "_is_tablet", False)),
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
        sockets = None
        raw_sockets = str(self._meta.get("sockets") or "").strip()
        if raw_sockets:
            try:
                sockets = int(raw_sockets)
            except ValueError:
                sockets = None
            if sockets is not None and sockets < 0:
                sockets = None
        if sockets is not None and not is_currency and not getattr(self, "_is_tablet", False):
            payload["sockets"] = sockets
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
        partial = bool(getattr(result, "partial", False))
        self._result = result
        if not partial:
            self._search_in_flight = False
        rows = list(getattr(result, "listings", []) or [])
        status = ""
        if not rows and not partial:
            error_text = self._error_text(result)
            if error_text not in ("Цена не найдена", "Price not found"):
                status = error_text
        _price_line, info_line = self._result_lines()
        self._sync_listing(
            rows=rows,
            status=status,
            searching=partial,
            info_line=info_line,
        )
        if not partial and getattr(self, "_auto_pending", False):
            self._auto_pending = False
            self._schedule_auto_search(AUTO_SEARCH_RETRY_MS)

    def post_result(self, result) -> None:
        try:
            self._queue.put(result)
        except Exception:
            pass

    def post_trial_rows(self, rows, status: str = "", searching: bool = False) -> None:
        try:
            self._queue.put({
                "__trial_rows__": True,
                "rows": list(rows or []),
                "status": str(status or ""),
                "searching": bool(searching),
            })
        except Exception:
            pass

    def _apply_trial_rows(self, rows, status: str = "", searching: bool = False) -> None:
        if getattr(self, "_closed", False):
            return
        self._trial_rows = [row for row in (rows or []) if isinstance(row, dict)]
        self._is_trial = bool(self._trial_rows)
        self._trial_status = str(status or "")
        self._trial_searching = bool(searching)
        new_h = self._layout_height()
        self._scroll_max = max(0.0, new_h - self._rows_area_h)
        self._scroll = min(self._scroll, self._scroll_max)
        try:
            self._render()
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
        self._rows = [row for row in (rows or []) if isinstance(row, dict)]
        self._status = str(status or "")
        self._searching = bool(searching)
        self._info_line = str(info_line or "")
        if not self._rows:
            self._selected_listing = None
        elif self._selected_listing is None or self._selected_listing >= len(self._rows):
            self._selected_listing = 0
        try:
            self._render()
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
                item = self._queue.get_nowait()
                if isinstance(item, dict) and item.get("__trial_rows__"):
                    self._apply_trial_rows(
                        item.get("rows"), item.get("status", ""), item.get("searching", False)
                    )
                else:
                    self._apply_result(item)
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
        popup = getattr(self, "_rarity_popup", None)
        if popup is not None:
            try:
                if popup.winfo_exists() and _point_in_window(popup, x, y):
                    return True
            except Exception:
                pass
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
            # Используем координаты Tk (они совпадают с системой координат geometry)
            # и виртуальный экран, чтобы окно гарантированно помещалось на мониторе.
            try:
                pointer_x = self.window.winfo_pointerx()
                pointer_y = self.window.winfo_pointery()
            except Exception:
                pointer_x, pointer_y = 0, 0
            vx = self.window.winfo_vrootx()
            vy = self.window.winfo_vrooty()
            vw = self.window.winfo_vrootwidth() or self.window.winfo_screenwidth()
            vh = self.window.winfo_vrootheight() or self.window.winfo_screenheight()
            margin = 12
            x = pointer_x + 24
            if x + self._cw > vx + vw - margin:
                x = pointer_x - self._cw - 24
            x = max(vx + margin, min(x, vx + vw - self._cw - margin))
            y = pointer_y - int(self._ch * 0.35)
            y = max(vy + margin, min(y, vy + vh - self._ch - margin))
            self.window.geometry(f"{self._cw}x{self._ch}+{int(x)}+{int(y)}")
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
        if getattr(self, "_rarity_popup", None) is not None:
            rect = getattr(self, "_rarity_rect", None)
            inside_rarity = rect is not None and rect[0] <= lx <= rect[2] and rect[1] <= ly <= rect[3]
            if not inside_rarity:
                self._close_rarity_popup()
        range_bar = self._range_bar_at(lx, ly)
        if range_bar is not None:
            left_x = float(range_bar["left_x"])
            right_x = float(range_bar["right_x"])
            if abs(lx - left_x) <= abs(lx - right_x):
                which, handle_x = "min", left_x
            else:
                which, handle_x = "max", right_x
            drag = dict(range_bar)
            drag["which"] = which
            if abs(lx - handle_x) <= PROP_RANGE_HANDLE_HIT:
                drag["grab_dx"] = lx - handle_x
            else:
                drag["grab_dx"] = 0.0
            self._range_drag = drag
            self._range_apply_lx(lx)
            return
        hbar = self._hbar_at(lx, ly)
        if hbar is not None:
            max_offset = float(hbar.get("max_offset", 0.0))
            if max_offset > 0.0:
                track_x0 = float(hbar["track_x0"])
                track_w = float(hbar["track_w"])
                thumb_w = float(hbar["thumb_w"])
                offset = float(hbar["offset"])
                thumb_x0 = track_x0 + (track_w - thumb_w) * (offset / max_offset)
                if thumb_x0 - 2.0 <= lx <= thumb_x0 + thumb_w + 2.0:
                    start_offset = offset
                else:
                    span = max(1.0, track_w - thumb_w)
                    ratio = max(0.0, min(1.0, (lx - track_x0 - thumb_w / 2.0) / span))
                    start_offset = ratio * max_offset
                    self._hscroll[hbar["stat_id"]] = start_offset
                    self._render()
                self._hbar_drag = {
                    "stat_id": hbar["stat_id"],
                    "start_x": lx,
                    "start_offset": start_offset,
                    "track_w": track_w,
                    "thumb_w": thumb_w,
                    "max_offset": max_offset,
                }
            return
        hit = None
        for x0, y0, x1, y1, callback in reversed(self._regions):
            if x0 <= lx <= x1 and y0 <= ly <= y1:
                hit = callback
                break
        if hit is not None:
            hit()
            return
        if ly < PIPELINE_H + HEADER_H + 6:
            try:
                self._drag = (event.x_root - self.window.winfo_rootx(), event.y_root - self.window.winfo_rooty())
            except Exception:
                self._drag = None

    def _on_drag(self, event) -> None:
        if getattr(self, "_range_drag", None) is not None:
            try:
                lx = event.x / self._scale
            except Exception:
                return
            self._range_apply_lx(lx)
            return
        hdrag = getattr(self, "_hbar_drag", None)
        if hdrag is not None:
            try:
                lx = event.x / self._scale
            except Exception:
                return
            span = max(1.0, float(hdrag["track_w"]) - float(hdrag["thumb_w"]))
            delta = (lx - float(hdrag["start_x"])) / span * float(hdrag["max_offset"])
            new_offset = float(hdrag["start_offset"]) + delta
            self._hscroll[hdrag["stat_id"]] = max(0.0, min(float(hdrag["max_offset"]), new_offset))
            self._render()
            return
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
        self._hbar_drag = None
        self._range_drag = None
        self._drag = None

    def _on_motion(self, event) -> None:
        lx = event.x / self._scale
        ly = event.y / self._scale
        range_bar = self._range_bar_at(lx, ly)
        if range_bar is not None:
            if self._cursor_name != "sb_h_double_arrow":
                self._cursor_name = "sb_h_double_arrow"
                self._hover_region = True
                try:
                    self.canvas.configure(cursor="sb_h_double_arrow")
                except Exception:
                    pass
            return
        hbar = self._hbar_at(lx, ly)
        if hbar is not None and float(hbar.get("max_offset", 0.0)) > 0.0:
            cursor_name = "sb_h_double_arrow"
            over = True
        else:
            over = False
            for x0, y0, x1, y1, _callback in self._regions:
                if x0 <= lx <= x1 and y0 <= ly <= y1:
                    over = True
                    break
            cursor_name = "hand2" if over else ""
        if cursor_name != getattr(self, "_cursor_name", "") or over != self._hover_region:
            self._cursor_name = cursor_name
            self._hover_region = over
            try:
                self.canvas.configure(cursor=cursor_name)
            except Exception:
                pass

    def _on_wheel(self, event) -> str:
        try:
            lx = event.x / self._scale
            ly = event.y / self._scale
        except Exception:
            lx, ly = 0.0, 0.0
        try:
            state_bits = int(getattr(event, "state", 0) or 0)
        except Exception:
            state_bits = 0
        if state_bits & 0x0001:
            hbar = self._hbar_at(lx, ly)
            if hbar is not None and float(hbar.get("max_offset", 0.0)) > 0.0:
                delta = int(getattr(event, "delta", 0) or 0)
                if not delta:
                    delta = int(getattr(event, "num", 0) or 0) * 3
                amount = 30.0 * (1 if delta < 0 else -1)
                current = float(self._hscroll.get(hbar["stat_id"], 0.0))
                self._hscroll[hbar["stat_id"]] = max(0.0, min(float(hbar["max_offset"]), current + amount))
                self._render()
                return "break"
        if not (self._rows_top - 0.5 <= ly <= self._rows_top + self._rows_area_h + 0.5):
            return "break"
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
        self._close_rarity_popup()
        if getattr(self, "_toast_job", None) is not None:
            try:
                self.window.after_cancel(self._toast_job)
            except Exception:
                pass
            self._toast_job = None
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
