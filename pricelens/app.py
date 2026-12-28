import os
import queue
import sys
import threading
import time
from pathlib import Path

from PIL import Image

from pricelens.clipboard import fetch_item_text
from pricelens.config import (
    GAME_LANGUAGES,
    load_config,
    migrate_game_language,
    migrate_scan_mode,
    save_config,
)
from pricelens.item_text import parse_item_text
from pricelens.jewel_menu import JewelChoiceWindow
from pricelens.kalguuran_gems import (
    GEM_LEVEL,
    find_gem,
    gem_by_item_id,
    gem_display_name,
    search_kalguuran_gem,
)
from pricelens.kalguuran_window import KalguuranWindow
from pricelens.unique_jewels import (
    jewel_by_item_id,
    jewel_choices_for_item,
    jewel_item_text,
    jewel_price_from_snapshot,
)
from pricelens.mod_menu import ListingWindow, ModMenuWindow, build_mod_options, mod_menu_title
from pricelens.mod_pricing import ModPriceChecker, ModPriceResult
from pricelens.mod_stats import BaseTypes, ModStats
from pricelens.trade_query import build_query_plans, resolve_category, resolve_names
from pricelens.trial_uniques import (
    UNIQUE_PRICE_CATEGORIES,
    trial_for_item,
    trial_for_item_id,
    trial_rows,
)
from pricelens.dictionary import Dictionary
from pricelens.hotkey import (
    HotkeyListener,
    hotkey_error_text,
    normalize_hotkey,
    parse_hotkey,
)
from pricelens.name_sync import sync_missing_names
from pricelens.ninja_client import fetch_leagues, get_prices, get_unique_prices
from pricelens.overlay import PriceOverlay, format_label
from pricelens.prices import format_price, price_links
from pricelens.recognizer import ocr_lines
from pricelens.screen import (
    capture_around_cursor,
    cursor_pos,
    enable_dpi_awareness,
    is_game_foreground,
    primary_monitor_size,
)
from pricelens.settings_window import SettingsWindow, interval_text
from pricelens.tray import Tray
from pricelens.updater import DEFAULT_REPO, UpdateManager, resolve_update_token
from pricelens.version import __version__, display_version

_SOURCE_ROOT = Path(__file__).resolve().parent.parent


def resolve_project_root(frozen: bool, exe_dir: Path, source_root: Path) -> Path:
    if not frozen:
        return source_root
    for candidate in (exe_dir, exe_dir.parent, exe_dir.parent.parent):
        if (candidate / "config.json").exists() or (candidate / "cache").exists():
            return candidate
    return exe_dir


PROJECT_ROOT = resolve_project_root(
    bool(getattr(sys, "frozen", False)),
    Path(sys.executable).resolve().parent,
    _SOURCE_ROOT,
)


def _empty_snapshot(league: str = "") -> dict:
    return {
        "league": league,
        "fetched_at": 0.0,
        "rates": {"chaos_per_div": 0.0, "exalted_per_div": 0.0},
        "items": {},
    }


class PriceEngine:
    def __init__(self, config: dict, cache_dir: Path) -> None:
        self.config = config or {}
        self.cache_dir = Path(cache_dir)
        self.league = self.config.get("league", "")
        self.refresh_minutes = self.config.get("refresh_minutes", 10)
        self.snapshot: dict = _empty_snapshot(self.league)
        # Снимок уникальных цен poe.ninja (уникальные самоцветы и др. предметы):
        # даёт цену в быстром скане для предметов вне основного снимка.
        self.unique_snapshot: dict | None = None
        self._unique_checked_at: float = 0.0
        self.dictionary: Dictionary | None = None
        self._name_attempts: set[str] = set()
        self._lock = threading.Lock()
        self._refresh_lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._refresh()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _refresh(self, force: bool = False) -> bool:
        if not self._refresh_lock.acquire(blocking=False):
            return False
        try:
            with self._lock:
                previous = self.snapshot
            try:
                snapshot = get_prices(
                    self.league,
                    self.cache_dir,
                    refresh_minutes=0 if force else self.refresh_minutes,
                )
            except Exception:
                snapshot = None
            if not isinstance(snapshot, dict):
                return False
            if force:
                try:
                    old_at = float((previous or {}).get("fetched_at") or 0)
                    new_at = float(snapshot.get("fetched_at") or 0)
                except (TypeError, ValueError, AttributeError):
                    old_at = new_at = 0.0
                if new_at <= old_at:
                    return False
            with self._lock:
                self.snapshot = snapshot
            self._refresh_unique(force=force)
            if self.dictionary is not None:
                self._sync_names(snapshot)
            return True
        finally:
            self._refresh_lock.release()

    def _refresh_unique(self, force: bool = False) -> None:
        """Подтянуть снимок уникальных цен poe.ninja (нужен для быстрого скана уникальных самоиветов)."""
        now = time.time()
        try:
            interval = max(1.0, float(self.refresh_minutes or 10)) * 60.0
        except (TypeError, ValueError):
            interval = 600.0
        if not force and self._unique_checked_at and now - self._unique_checked_at < interval:
            return
        self._unique_checked_at = now
        try:
            snapshot = get_unique_prices(
                self.league, self.cache_dir, UNIQUE_PRICE_CATEGORIES
            )
        except Exception:
            snapshot = None
        if isinstance(snapshot, dict):
            with self._lock:
                self.unique_snapshot = snapshot

    def _sync_names(self, snapshot: dict) -> None:
        """Подтянуть названия новых предметов с poe2db и пересобрать словарь."""
        if not isinstance(snapshot, dict):
            return
        items = snapshot.get("items")
        if not isinstance(items, dict):
            return
        try:
            added = sync_missing_names(
                self.cache_dir, items, attempted=self._name_attempts
            )
        except Exception:
            return
        if not added:
            return
        try:
            self.dictionary = Dictionary.from_cache_dir(self.cache_dir)
        except Exception:
            pass

    def refresh_now(self) -> bool:
        """Обновить цены немедленно, игнорируя возраст кэша."""
        return self._refresh(force=True)

    def set_league(self, league: str) -> bool:
        league = str(league or "").strip()
        if not league or league == self.league:
            return False
        with self._lock:
            self.league = league
            self.config["league"] = league
            self.snapshot = _empty_snapshot(league)
            self.unique_snapshot = None
            self._unique_checked_at = 0.0
        return True

    def set_refresh_minutes(self, minutes) -> bool:
        try:
            value = max(0, int(round(float(minutes))))
        except (TypeError, ValueError):
            return False
        changed = value != self.refresh_minutes
        self.refresh_minutes = value
        self.config["refresh_minutes"] = value
        return changed

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                minutes = float(self.refresh_minutes or 0)
            except (TypeError, ValueError):
                minutes = 0.0
            if minutes <= 0:
                # «вручную»: не крутим цикл вхолостую, но проверяем настройку раз в минуту
                delay = 60.0
            else:
                delay = minutes * 60.0
            if self._stop.wait(delay):
                break
            if minutes > 0:
                self._refresh()

    def stop(self) -> None:
        self._stop.set()

    def in_snapshot(self, item_id: str | None) -> bool:
        if not item_id:
            return False
        with self._lock:
            snapshot = self.snapshot
            unique_snapshot = self.unique_snapshot
        items = snapshot.get("items") if isinstance(snapshot, dict) else None
        if isinstance(items, dict) and item_id in items:
            return True
        return jewel_price_from_snapshot(jewel_by_item_id(item_id), unique_snapshot) is not None

    def _unique_price_div(self, item_id: str | None) -> float | None:
        if not item_id:
            return None
        jewel = jewel_by_item_id(item_id)
        if jewel is None:
            return None
        with self._lock:
            unique_snapshot = self.unique_snapshot
        return jewel_price_from_snapshot(jewel, unique_snapshot)

    def _price_components(self, item_id: str | None):
        if not item_id:
            return None
        with self._lock:
            snapshot = self.snapshot
        items = snapshot.get("items") if isinstance(snapshot, dict) else None
        item = items.get(item_id) if isinstance(items, dict) else None
        price_div = None
        if isinstance(item, dict):
            try:
                price_div = float(item.get("price_div") or 0)
            except (TypeError, ValueError):
                price_div = None
            if price_div is not None and price_div <= 0:
                price_div = None
        if price_div is None:
            price_div = self._unique_price_div(item_id)
        if price_div is None or price_div <= 0:
            return None
        rates = snapshot.get("rates") if isinstance(snapshot.get("rates"), dict) else {}
        try:
            chaos_per_div = float(rates.get("chaos_per_div") or 0)
            exalted_per_div = float(rates.get("exalted_per_div") or 0)
        except (TypeError, ValueError):
            return None
        if chaos_per_div <= 0 or exalted_per_div <= 0:
            return None
        return price_div, chaos_per_div, exalted_per_div

    def language(self) -> str:
        language = str(self.config.get("game_language") or "ru").strip().lower()
        if language.startswith("en"):
            return "en"
        if language in ("zh", "zh-hans", "zh-cn", "zh-sg") or language.startswith("zh-hans") or language.startswith("zh-cn"):
            return "zh"
        return "ru"

    def price_text(self, item_id: str | None) -> str | None:
        parts = self._price_components(item_id)
        if parts is None:
            return None
        return format_price(*parts, language=self.language())

    def price_currency(self, item_id: str | None) -> str | None:
        parts = self._price_components(item_id)
        if parts is None:
            return None
        price_div, chaos_per_div, _exalted_per_div = parts
        if round(price_div, 4) >= 1.0:
            return "divine"
        if round(price_div * chaos_per_div, 4) >= 1.0:
            return "chaos"
        return "exalted"

    def price_text_div(self, value_div: float | None) -> str | None:
        parts = self.price_rates()
        if parts[0] <= 0 or parts[1] <= 0:
            return None
        return format_price(value_div, parts[0], parts[1], language=self.language())

    def price_currency_div(self, value_div: float | None) -> str | None:
        if not value_div or value_div <= 0:
            return None
        chaos_per_div, _exalted_per_div = self.price_rates()
        if round(value_div, 4) >= 1.0:
            return "divine"
        if chaos_per_div > 0 and round(value_div * chaos_per_div, 4) >= 1.0:
            return "chaos"
        return "exalted"

    def plate_text(self, item_id: str | None) -> str | None:
        """Цена для плашки; «Цена не найдена» для известного словарю предмета без цены в снимке."""
        price = self.price_text(item_id)
        if price:
            return price
        known = item_id is not None and (
            self.in_snapshot(item_id)
            or (self.dictionary is not None and item_id in getattr(self.dictionary, "names", {}))
        )
        if not known:
            return None
        lang = self.language()
        if lang == "en":
            return "Price not found"
        if lang == "zh":
            return "未找到價格"
        return "Цена не найдена"

    def price_rates(self) -> tuple[float, float]:
        with self._lock:
            snapshot = self.snapshot if isinstance(self.snapshot, dict) else {}
        rates = snapshot.get("rates") if isinstance(snapshot.get("rates"), dict) else {}
        try:
            chaos = float(rates.get("chaos_per_div") or 0)
            exalted = float(rates.get("exalted_per_div") or 0)
        except (TypeError, ValueError):
            return 0.0, 0.0
        return chaos, exalted

    def plate_data(self) -> dict:
        with self._lock:
            snapshot = self.snapshot if isinstance(self.snapshot, dict) else {}
        rates = snapshot.get("rates") if isinstance(snapshot.get("rates"), dict) else {}
        league = snapshot.get("league") or self.league or ""
        detail = league
        try:
            fetched_at = float(snapshot.get("fetched_at") or 0)
        except (TypeError, ValueError):
            fetched_at = 0.0
        return {
            "detail": detail,
            "links": price_links(
                rates.get("chaos_per_div"),
                rates.get("exalted_per_div"),
                language=self.language(),
            ),
            "fetched_at": fetched_at,
        }

    def name_en(self, item_id: str | None) -> str | None:
        if not item_id:
            return None
        with self._lock:
            snapshot = self.snapshot
        items = snapshot.get("items") if isinstance(snapshot, dict) else None
        if isinstance(items, dict):
            item = items.get(item_id)
            if isinstance(item, dict) and item.get("name_en"):
                return item.get("name_en")
        if self.dictionary is not None:
            return self.dictionary.name_en(item_id)
        return None

    def name_ru(self, item_id: str | None) -> str | None:
        if not item_id:
            return None
        if self.dictionary is not None:
            name = self.dictionary.name_ru(item_id)
            if name:
                return name
        with self._lock:
            snapshot = self.snapshot
        items = snapshot.get("items") if isinstance(snapshot, dict) else None
        if isinstance(items, dict):
            item = items.get(item_id)
            if isinstance(item, dict):
                name_en = item.get("name_en")
                if name_en:
                    return name_en
        return None

    def name_zh(self, item_id: str | None) -> str | None:
        if not item_id or self.dictionary is None:
            return None
        return self.dictionary.name_zh(item_id)

    def name(self, item_id: str | None, language: str | None = None) -> str | None:
        lang = language or self.language()
        if lang == "zh":
            return self.name_zh(item_id) or self.name_en(item_id) or self.name_ru(item_id)
        if lang == "en":
            return self.name_en(item_id) or self.name_ru(item_id)
        return self.name_ru(item_id) or self.name_en(item_id)


def should_recognize(last_rect, last_time_ms, rect, now_ms, recheck_ms) -> bool:
    return rect != last_rect or (now_ms - last_time_ms) >= recheck_ms


def should_hide(shown: bool, last_seen_ms: float, now_ms: float, absence_ms: float) -> bool:
    return bool(shown) and (now_ms - last_seen_ms) >= absence_ms


MOVE_EPS = 6
MIN_BODY_LINES = 2
RESCAN_DISTANCE = 12
MAX_RETRIES_AT_SPOT = 8
FAST_POLL_MS = 60
HOTKEY_POLL_MS = 15
FALLBACK_OCR_SCALES = (1.5, 1.0, 1.25)
BASE_OCR_SCALE = 1.25
BASE_OCR_HEIGHT = 1440
OCR_SCALE_MIN = 1.0
OCR_SCALE_MAX = 1.7
CLIPBOARD_READ_TIMEOUT = 0.4


def match_clipboard_item(
    text: str,
    dictionary,
    threshold: float = 0.88,
    base_types=None,
    language: str = "ru",
) -> str | None:
    """Найти id предмета по базе из скопированного текста предмета (без модов).

    Для волшебных предметов полное имя игнорируется — используется только база.
    """
    if dictionary is None or not isinstance(text, str) or not text.strip():
        return None
    item = parse_item_text(text)
    if item is None:
        return None
    # Калгууранские камни: имена и псевдонимы из собственного списка важнее trade2_bases,
    # где часть русских названий поддержек перепутана.
    gem = find_gem(item.base_type) or find_gem(item.name)
    if gem is not None:
        return gem.item_id
    names: list[str] = []

    def add_name(value) -> None:
        cleaned = str(value or "").strip()
        if cleaned and cleaned not in names:
            names.append(cleaned)

    resolved_base = None
    if base_types is not None:
        for source in (item.base_type, item.name):
            if not source:
                continue
            resolved = base_types.base(source, language)
            if resolved:
                resolved_base = resolved
                break
        if resolved_base:
            add_name(resolved_base)
    if not (item.rarity == "magic" and resolved_base):
        add_name(item.base_type)
        add_name(item.name)

    best_id = None
    best_score = -1.0
    for name in names:
        for item_id, score in dictionary.lookup(name, threshold):
            if score > best_score:
                best_score = score
                best_id = item_id
    return best_id


def quick_scan_log_name(item, fallback: str = "") -> str:
    """Название предмета для строки лога быстрого сканирования."""
    fallback_text = str(fallback or "").strip()
    if item is None:
        return fallback_text
    name = str(getattr(item, "name", "") or "").strip()
    base = str(getattr(item, "base_type", "") or "").strip()
    if name and base and name != base:
        return f"{name} ({base})"
    return base or name or fallback_text


def is_tablet_item(item) -> bool:
    """Плитка ли предмет: только у плиток скрыт уровень и свои настройки прайс-чека."""
    if item is None:
        return False
    return (
        getattr(item, "uses_remaining", None) is not None
        or resolve_category(item) == "map.tablet"
    )


def scale_for_resolution(height: int, base_height: int = BASE_OCR_HEIGHT, width: int = 0) -> float:
    """Масштаб OCR под разрешение экрана: на 1080p тултип мельче, чем на 1440p."""
    try:
        height = int(height or 0)
    except (TypeError, ValueError):
        height = 0
    if height <= 0:
        return BASE_OCR_SCALE
    short_side = height
    if width:
        try:
            short_side = min(int(width), height) or height
        except (TypeError, ValueError):
            short_side = height
    scale = BASE_OCR_SCALE * float(base_height) / float(short_side)
    scale = max(OCR_SCALE_MIN, min(OCR_SCALE_MAX, scale))
    return round(scale, 2)


def choose_ocr_scale(cfg: dict, width: int = 0, height: int = 0) -> float:
    if not cfg.get("ocr_scale_auto", True):
        try:
            return float(cfg.get("ocr_scale", BASE_OCR_SCALE))
        except (TypeError, ValueError):
            return BASE_OCR_SCALE
    return scale_for_resolution(height, width=width)


def fallback_scales(primary: float) -> list[float]:
    try:
        primary = float(primary or 1.0)
    except (TypeError, ValueError):
        primary = 1.0
    if primary > max(FALLBACK_OCR_SCALES):
        candidates = [
            min(OCR_SCALE_MAX, round(primary * 1.05, 2)),
            round(primary * 0.85, 2),
            1.0,
        ]
    else:
        candidates = list(FALLBACK_OCR_SCALES)
    out: list[float] = []
    for alt in candidates:
        if abs(alt - primary) < 0.02:
            continue
        alt = round(min(OCR_SCALE_MAX, max(OCR_SCALE_MIN, alt)), 2)
        if any(abs(alt - s) < 0.02 for s in out):
            continue
        out.append(alt)
    return out


def manhattan(a, b) -> int:
    return abs(int(a[0]) - int(b[0])) + abs(int(a[1]) - int(b[1]))


def cursor_moved(prev_pos, cursor, move_eps: int = MOVE_EPS) -> bool:
    return prev_pos is None or manhattan(prev_pos, cursor) > move_eps


def should_hide_on_move(shown: bool, cursor, shown_pos, hide_distance: int = 24) -> bool:
    return bool(shown) and shown_pos is not None and manhattan(cursor, shown_pos) > hide_distance


def can_scan_again(
    same_spot: bool,
    shown: bool,
    attempts: int,
    since_last_ms: float,
    retry_ms: float,
    max_retries: int = MAX_RETRIES_AT_SPOT,
) -> bool:
    if not same_spot:
        return True
    return (not shown) and attempts < max_retries and since_last_ms >= retry_ms


def reset_show_state(state: dict) -> None:
    state["shown"] = False
    state["last_seen"] = 0.0
    state["title"] = None
    state["anchor"] = None
    state["item_id"] = None
    state["plate_cursor"] = None
    state["shown_pos"] = None
    state["plate"] = None


def hover_step(
    state: dict,
    cursor,
    now_ms: float,
    settle_ms: float = 100.0,
    hide_distance: int = 24,
    retry_ms: float = 250.0,
    max_retries: int = MAX_RETRIES_AT_SPOT,
) -> tuple[str, bool]:
    """Шаг логики наведения. Возвращает (action, fast).

    action: "move" — курсор движется, не сканировать; "hide" — скрыть плашку и не сканировать;
    "wait" — курсор только остановился, ждём settle; "skip" — скан ещё рано или лимит попыток;
    "scan" — можно захватывать кадр и делать OCR.
    """
    prev = state.get("cursor")
    if prev is None or manhattan(prev, cursor) > MOVE_EPS:
        state["cursor"] = cursor
        state["still_since"] = now_ms
        hide = should_hide_on_move(state.get("shown", False), cursor, state.get("shown_pos"), hide_distance)
        if hide:
            reset_show_state(state)
        if state.get("scanned_pos") is not None and manhattan(cursor, state["scanned_pos"]) > RESCAN_DISTANCE:
            state["attempts"] = 0
        return ("hide" if hide else "move"), True
    if now_ms - state.get("still_since", 0.0) < settle_ms:
        return "wait", True
    same_spot = (
        state.get("scanned_pos") is not None
        and manhattan(cursor, state["scanned_pos"]) <= RESCAN_DISTANCE
    )
    since_last = now_ms - state.get("last_scan_at", 0.0)
    if not can_scan_again(
        same_spot,
        state.get("shown", False),
        state.get("attempts", 0),
        since_last,
        retry_ms,
        max_retries,
    ):
        pending = state.get("shown", False) or (
            same_spot and state.get("attempts", 0) < max_retries and since_last >= retry_ms
        )
        return "skip", pending
    state["scanned_pos"] = cursor
    state["last_scan_at"] = now_ms
    state["attempts"] = state.get("attempts", 0) + 1
    return "scan", True


def _candidates(lines, dictionary, threshold: float):
    out = []
    for text, bbox in lines or []:
        try:
            matches = dictionary.lookup(text, threshold)
        except Exception:
            matches = []
        for item_id, score in matches or []:
            out.append((score, item_id, bbox))
    return out


def match_lines(lines, dictionary, threshold: float = 0.82):
    best = None
    for score, item_id, bbox in _candidates(lines, dictionary, threshold):
        if best is None or score > best[0]:
            best = (score, item_id, bbox)
    if best is None:
        return None
    return best[1], best[2]


def word_count(text: str) -> int:
    return len([part for part in (text or "").replace("\u2014", " ").replace("-", " ").split() if any(ch.isalnum() for ch in part)])


def centered_body_lines(
    title_bbox,
    lines,
    tolerance: int = 12,
    max_below: int = 250,
    min_width_ratio: float = 0.5,
    stop_y: float | None = None,
    frame_width: int | None = None,
):
    """Строки описания тултипа под заголовком: выровнены по центру и достаточно широкие.

    Если тултип шире кадра вокруг курсора (например, в окне рунокузницы он показан
    по центру экрана, а курсор далеко слева), правый край длинных строк описания
    обрезается и их центр смещается влево. Такие строки, упёршиеся в край кадра и
    всё ещё накрывающие центр заголовка, тоже засчитываем.
    """
    ax, ay, w, h = title_bbox
    center = ax + w / 2.0
    clip_tol = max(24, int(frame_width * 0.02)) if frame_width else 0
    count = 0
    for _text, (lx, ly, lw, lh) in lines or []:
        if ly <= ay + h - 2 or ly > ay + h + max_below:
            continue
        if stop_y is not None and ly >= stop_y:
            continue
        if lw < w * min_width_ratio:
            continue
        aligned = abs((lx + lw / 2.0) - center) <= tolerance
        clipped_at_edge = frame_width is not None and (
            (lx + lw) >= frame_width - clip_tol or lx <= clip_tol
        )
        spans_center = lx <= center <= lx + lw
        if (aligned or (clipped_at_edge and spans_center)) and abs(lx - ax) >= 8:
            count += 1
    return count


def is_subtitle_line(bbox, lines, tolerance: int = 12) -> bool:
    """Похожа ли строка на подзаголовок тултипа (тип предмета), а не на отдельный предмет.

    В тултипе эссенций под названием («Жидкая зависть») идёт строка типа («Сущность Бездны»),
    которая сама есть в словаре. Она уже и ниже названия, отделена от него небольшим
    промежутком и выровнена по центру — по этим признакам её не считаем чужой меткой.
    """
    cx, cy, cw, ch = bbox
    center = cx + cw / 2.0
    for _text, (lx, ly, lw, lh) in lines or []:
        if lh <= ch:
            continue
        if ly + lh > cy + 4:
            continue
        if cy - (ly + lh) > max(8, int(lh * 0.9)):
            continue
        if abs((lx + lw / 2.0) - center) <= tolerance:
            return True
    return False


def next_title_top(title_bbox, candidates, tolerance: int = 12, lines=None):
    """Верх ближайшей строки-названия другого предмета под заголовком, выровненной с ним по центру.

    В длинном списке метка строки над тултипом выровнена по центру с заголовком тултипа,
    и строки описания тултипа иначе засчитываются ей как собственное описание.
    """
    ax, ay, w, h = title_bbox
    center = ax + w / 2.0
    limit = ay + h - 2
    blocker = None
    for _score, _item_id, bbox in candidates or []:
        bx, by, bw, bh = bbox
        if by <= limit or bbox == title_bbox:
            continue
        if abs((bx + bw / 2.0) - center) > tolerance:
            continue
        if is_subtitle_line(bbox, lines, tolerance):
            continue
        if blocker is None or by < blocker:
            blocker = by
    return blocker


def filter_lines_in_rect(lines, rect):
    """Убрать из OCR-строк нашу плашку (она рисуется поверх игры и может попасть в кадр)."""
    if not rect:
        return list(lines or [])
    rx, ry, rw, rh = rect
    out = []
    for text, bbox in lines or []:
        x, y, w, h = bbox
        cx, cy = x + w / 2.0, y + h / 2.0
        if rx <= cx <= rx + rw and ry <= cy <= ry + rh:
            continue
        out.append((text, bbox))
    return out


def filter_dim_lines(image, lines, min_brightness: int = 100):
    """Убрать строки тусклого текста, видимого сквозь полупрозрачный тултип.

    Тултип PoE 2 полупрозрачный: метки предметов тайника под ним просвечивают и попадают в OCR
    (например, «Сущность Бездны» под заголовком «Разбавленная жидкая вина»). Их текст сильно
    затемнён альфой: 95-й перцентиль яркости ~69, у настоящего текста тултипа 116–254.
    """
    if image is None or not hasattr(image, "crop"):
        return list(lines or [])
    try:
        gray = image.convert("L")
    except Exception:
        return list(lines or [])
    out = []
    for item in lines or []:
        try:
            _text, bbox = item
            x, y, w, h = bbox
            x0 = max(0, int(x))
            y0 = max(0, int(y))
            x1 = min(gray.width, int(x + w))
            y1 = min(gray.height, int(y + h))
            if x1 <= x0 or y1 <= y0:
                out.append(item)
                continue
            hist = gray.crop((x0, y0, x1, y1)).histogram()
            total = sum(hist)
            if total <= 0:
                out.append(item)
                continue
            need = total * 0.05
            acc = 0
            level = 0
            for value in range(255, -1, -1):
                acc += hist[value]
                if acc >= need:
                    level = value
                    break
            if level >= min_brightness:
                out.append(item)
        except Exception:
            out.append(item)
    return out


def choose_title_candidate(lines, dictionary, threshold: float = 0.88, frame_width: int | None = None):
    """Выбрать заголовок настоящего тултипа, а не метку предмета в сетке/списке тайника.

    У тултипа под заголовком идёт плотный блок описания, выровненный по его центру;
    метки предметов такого блока не имеют, поэтому кадр без тултипа не даёт ложной цены.
    Строки под ближайшей выровненной меткой другого предмета не считаются описанием:
    иначе в длинном списке метка над тултипом перехватывает его строки описания.
    """
    candidates = _candidates(lines, dictionary, threshold)
    texts = {}
    for text, bbox in lines or []:
        texts.setdefault(bbox, text)
    body_cache = {}

    best = None
    best_key = None
    for score, item_id, bbox in candidates:
        if bbox not in body_cache:
            body_cache[bbox] = centered_body_lines(
                bbox,
                lines,
                stop_y=next_title_top(bbox, candidates, lines=lines),
                frame_width=frame_width,
            )
        body = body_cache[bbox]
        if body < MIN_BODY_LINES:
            continue
        key = (body, score, word_count(texts.get(bbox, "")), bbox[3])
        if best_key is None or key > best_key:
            best_key = key
            best = (item_id, bbox)
    return best


def scan_frame(
    frame,
    language: str,
    scale: float,
    dictionary,
    threshold: float,
    ocr_fn=ocr_lines,
    own_rect=None,
):
    """OCR кадра основным масштабом; если совпадения нет — пробует резервные масштабы."""
    scale = float(scale or 1.0)
    frame_width = getattr(frame, "width", None)
    lines = filter_dim_lines(frame, filter_lines_in_rect(ocr_fn(frame, language, scale), own_rect))
    found = choose_title_candidate(lines, dictionary, threshold, frame_width=frame_width)
    if found:
        return found, lines
    for alt in fallback_scales(scale):
        alt_lines = filter_dim_lines(frame, filter_lines_in_rect(ocr_fn(frame, language, alt), own_rect))
        alt_found = choose_title_candidate(alt_lines, dictionary, threshold, frame_width=frame_width)
        if alt_found:
            return alt_found, alt_lines
    return None, lines


def tooltip_bbox(title_bbox, lines, max_below: int = 250, pad_x: int = 400):
    tx, ty, tw, th = title_bbox
    x0, y0, x1, y1 = tx, ty, tx + tw, ty + th
    for _text, (x, y, w, h) in lines or []:
        if ty - 20 <= y <= ty + max_below and (x + w) >= tx - pad_x and x <= tx + tw + pad_x:
            x0 = min(x0, x)
            y0 = min(y0, y)
            x1 = max(x1, x + w)
            y1 = max(y1, y + h)
    return (x0, y0, x1 - x0, y1 - y0)


def choose_anchor(
    shown: bool,
    current_item,
    current_title,
    current_anchor,
    item_id,
    new_title,
    new_anchor,
    tolerance: int = 20,
):
    if (
        not shown
        or current_item != item_id
        or current_anchor is None
        or current_title is None
        or abs(new_title[0] - current_title[0]) > tolerance
        or abs(new_title[1] - current_title[1]) > tolerance
    ):
        return new_title, new_anchor
    return current_title, current_anchor


def _save_image(image, path: Path) -> None:
    if hasattr(image, "save"):
        image.save(path)
    else:
        Image.fromarray(image).save(path)


def save_debug(frame_bgr, rect, title_crop, item_id, text, debug_dir: Path) -> None:
    debug_dir = Path(debug_dir)
    try:
        debug_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        return
    ms = int(time.time() * 1000)
    if frame_bgr is not None:
        try:
            _save_image(frame_bgr, debug_dir / f"frame_{ms}.png")
        except Exception:
            pass
    if title_crop is not None:
        try:
            _save_image(title_crop, debug_dir / f"title_{ms}.png")
        except Exception:
            pass


def _load_dictionary(cache_dir: Path) -> Dictionary:
    ru_names = cache_dir / "ru_names.json"
    if not ru_names.exists():
        print(
            f"Предупреждение: словарь {ru_names} не найден — названия предметов не будут переводиться. "
            "Запустите: python tools/build_dictionary.py",
            file=sys.stderr,
        )
        return Dictionary({})
    return Dictionary.from_cache_dir(cache_dir)


def format_updated_at(fetched_at) -> str:
    try:
        timestamp = float(fetched_at or 0)
    except (TypeError, ValueError):
        return ""
    if timestamp <= 0:
        return ""
    try:
        return time.strftime("%H:%M", time.localtime(timestamp))
    except (OSError, OverflowError, ValueError):
        return ""


def plate_links(links, fetched_at, language: str = "ru") -> list[str]:
    out = list(links or [])
    updated = format_updated_at(fetched_at)
    if updated:
        code = str(language or "ru").strip().lower()
        if code.startswith("en"):
            prefix = "Prices updated"
        elif code in ("zh", "zh-hans", "zh-cn", "zh-sg") or code.startswith("zh-hans") or code.startswith("zh-cn"):
            prefix = "價格已更新"
        else:
            prefix = "Прайс обновлен"
        out.append(f'{prefix} - "{updated}"')
    return out


def update_tray_presentation(state: dict) -> dict:
    status = state.get("status", "idle")
    latest = state.get("latest")
    version = getattr(latest, "version", None) if latest is not None else None
    error = str(state.get("error") or "").strip()
    if status == "checking":
        return {"version": version, "status_text": "Проверяю обновления…", "busy": True}
    if status == "available":
        return {"version": version, "status_text": "", "busy": False}
    if status == "downloading":
        return {"version": version, "status_text": f"Скачивание обновления v{version}…", "busy": True}
    if status == "applying":
        return {"version": version, "status_text": "Установка обновления…", "busy": True}
    if status == "error":
        text = f"Ошибка обновления: {error}" if error else "Ошибка обновления"
        if len(text) > 90:
            text = text[:89] + "…"
        return {"version": version, "status_text": text, "busy": False}
    return {"version": None, "status_text": "", "busy": False}


def run(config_path: str = "config.json") -> None:
    print(f"PriceLens v{__version__}", file=sys.stderr)
    enable_dpi_awareness()
    config_file = PROJECT_ROOT / config_path
    cfg = load_config(config_file)
    migrated = migrate_scan_mode(cfg)
    migrated = migrate_game_language(cfg) or migrated
    if migrated:
        save_config(config_file, cfg)
    cache_dir = PROJECT_ROOT / "cache"

    screen_width, screen_height = primary_monitor_size()
    ocr_scale = choose_ocr_scale(cfg, screen_width, screen_height)
    print(
        f"OCR масштаб {ocr_scale} (экран {screen_width}x{screen_height}, "
        f"{'авто' if cfg.get('ocr_scale_auto', True) else 'вручную'})",
        file=sys.stderr,
    )

    engine = PriceEngine(cfg, cache_dir)
    engine.dictionary = _load_dictionary(cache_dir)
    engine.start()
    mod_stats = ModStats.from_file(cache_dir / "mod_stats.json")
    base_types = BaseTypes.from_file(cache_dir / "base_types.json")
    mod_checker = ModPriceChecker(
        config=cfg,
        mod_stats=mod_stats,
        base_types=base_types,
    )

    overlay = PriceOverlay(tuple(cfg["overlay_offset"]))
    game_title = cfg.get("game_title", "Path of Exile 2")
    idle_poll_ms = cfg.get("idle_poll_ms", 450)
    quit_event = threading.Event()
    update_flag = {"available": False, "latest": "", "status_text": "", "busy": False}

    hover_settle_ms = float(cfg.get("hover_settle_ms", 100))
    hide_distance = int(cfg.get("hide_distance", 24))
    retry_ms = float(cfg.get("retry_ms", 250))
    fast_poll_ms = max(30, min(int(cfg.get("poll_ms", 150)), FAST_POLL_MS))
    hotkey_poll_ms = max(10, min(int(cfg.get("poll_ms", 150)), HOTKEY_POLL_MS))

    scan_event = threading.Event()
    mod_event = threading.Event()
    kalguuran_event = threading.Event()
    kalguuran_request = threading.Event()
    kalguuran_state = {
        "window": None,
        "listing": None,
        "queue": None,
        "token": 0,
        "level": GEM_LEVEL,
    }
    mod_menu_pending: dict = {"data": None}
    mod_error_pending: dict = {"data": None}
    mod_lock = threading.Lock()
    mod_busy = threading.Event()
    settings_request = threading.Event()
    settings_state = {"window": None}
    mod_menu_state = {"window": None}
    tablet_trade_state = {"window": None, "queue": None, "cursor": None, "pos": None}
    jewel_choice_state = {"window": None}
    leagues_state = {"leagues": [], "loading": False}

    state = {
        "shown": False,
        "last_seen": 0.0,
        "cursor": None,
        "still_since": 0.0,
        "scanned_pos": None,
        "last_scan_at": 0.0,
        "attempts": 0,
        "shown_pos": None,
        "title": None,
        "anchor": None,
        "item_id": None,
        "plate_cursor": None,
        "plate": None,
        "mode": cfg.get("scan_mode", "hotkey"),
        "mod_shown": False,
    }

    def reset_show() -> None:
        reset_show_state(state)

    def show_known_item(item_id, anchor, title_box, cursor, now) -> bool:
        language = engine.language()
        text = engine.plate_text(item_id)
        name = engine.name(item_id, language)
        if not text or not name:
            return False
        state["attempts"] = 0
        if title_box is not None:
            title_now, anchor_now = choose_anchor(
                state["shown"],
                state["item_id"],
                state["title"],
                state["anchor"],
                item_id,
                title_box,
                anchor,
            )
        else:
            title_now, anchor_now = None, None
        if not state["shown"] or state["item_id"] != item_id:
            state["plate_cursor"] = cursor
            state["shown_pos"] = cursor
        state["title"] = title_now
        state["anchor"] = anchor_now
        state["item_id"] = item_id
        plate = engine.plate_data()
        links = plate_links(plate["links"], plate.get("fetched_at"), language)
        currency = engine.price_currency(item_id)
        icon = cache_dir / "icons" / f"{currency}.webp" if currency else None
        overlay.show(
            format_label(name, text),
            anchor_now,
            state["plate_cursor"],
            detail=plate["detail"],
            links=links,
            icon=icon,
            version=display_version(),
            update_available=update_flag["available"],
        )
        state["shown"] = True
        state["last_seen"] = now
        state["plate"] = (overlay.x, overlay.y, overlay.width, overlay.height)
        return True

    def tablet_window_closed() -> None:
        tablet_trade_state["window"] = None
        tablet_trade_state["queue"] = None
        tablet_trade_state["cursor"] = None
        tablet_trade_state["pos"] = None

    def jewel_choice_closed() -> None:
        jewel_choice_state["window"] = None

    def close_jewel_choice() -> None:
        window = jewel_choice_state.get("window")
        jewel_choice_state["window"] = None
        if window is not None:
            try:
                window.close()
            except Exception:
                pass

    def trial_rows_for(trial, snapshot=None, language=None) -> list[dict]:
        lang = engine.language() if language is None else language
        chaos, exalted = engine.price_rates()

        def format_price_fn(value_div):
            return format_price(value_div, chaos, exalted, language=lang) or ""

        return trial_rows(trial, snapshot, lang, format_price_fn)

    def close_tablet_trade_window() -> None:
        close_jewel_choice()
        window = tablet_trade_state.get("window")
        tablet_trade_state["window"] = None
        tablet_trade_state["queue"] = None
        tablet_trade_state["cursor"] = None
        tablet_trade_state["pos"] = None
        if window is not None:
            try:
                window.close()
            except Exception:
                pass

    def open_jewel_choice_window(jewels, cursor, language, on_select) -> bool:
        """Выпадающий выбор уникального самоцвета, когда отсканирована база с 2+ униками."""
        close_tablet_trade_window()
        if state["shown"]:
            overlay.hide()
        reset_show()
        lang = "en" if str(language or "").lower().startswith("en") else "ru"
        first = jewels[0]
        base_label = first.base_en if lang == "en" else first.base_ru
        title = (
            f"{base_label} — выберите предмет"
            if lang == "ru"
            else f"{base_label} — choose item"
        )

        def handle_select(jewel) -> None:
            if on_select is not None:
                on_select(jewel)

        try:
            window = JewelChoiceWindow(
                overlay.root,
                title,
                jewels,
                language=lang,
                on_select=handle_select,
                on_close=jewel_choice_closed,
            )
        except Exception as exc:
            print(f"Не удалось открыть выбор самоцвета: {exc}", file=sys.stderr)
            return False
        try:
            from pricelens.screen import monitor_rect_for_point

            mon_left, mon_top, mon_w, mon_h = monitor_rect_for_point(cursor[0], cursor[1])
            w_px = window.width_px()
            h_px = window.height_px()
            x = cursor[0] + 18
            if x + w_px > mon_left + mon_w:
                x = cursor[0] - w_px - 18
            x = max(mon_left, min(x, mon_left + mon_w - w_px))
            y = cursor[1] - h_px // 2
            y = max(mon_top, min(y, mon_top + mon_h - h_px))
            window.show_at(int(x), int(y))
        except Exception as exc:
            print(f"Не удалось показать выбор самоцвета: {exc}", file=sys.stderr)
            try:
                window.close()
            except Exception:
                pass
            return False
        jewel_choice_state["window"] = window
        return True

    def open_tablet_trade_window(text: str, item, cursor, now) -> bool:
        close_tablet_trade_window()
        if state["shown"]:
            overlay.hide()
        reset_show()
        lang = "en" if engine.language() == "en" else "ru"
        is_tablet = is_tablet_item(item)
        try:
            window = ListingWindow(
                overlay.root,
                language=lang,
                is_tablet=is_tablet,
                on_close=tablet_window_closed,
                on_open_search=lambda: open_url(
                    str(getattr(tablet_trade_state.get("window"), "_search_url", "") or "")
                ),
                on_search=None,
            )
        except Exception as exc:
            print(f"Не удалось открыть окно цен: {exc}", file=sys.stderr)
            return False
        result_queue: queue.Queue = queue.Queue()
        try:
            window.update_content(rows=[], searching=True)
            from pricelens.screen import monitor_rect_for_point

            mon_left, mon_top, mon_w, mon_h = monitor_rect_for_point(cursor[0], cursor[1])
            w_px = window.width_px()
            h_px = window.height_px()
            x = cursor[0] - w_px - 18
            if x < mon_left:
                x = cursor[0] + 18
            if x + w_px > mon_left + mon_w:
                x = max(mon_left, mon_left + mon_w - w_px)
            y = cursor[1] - h_px // 2
            y = max(mon_top, min(y, mon_top + mon_h - h_px))
            window.set_geometry(int(x), int(y))
            window.show()
        except Exception as exc:
            print(f"Не удалось показать окно цен: {exc}", file=sys.stderr)
            try:
                window.close()
            except Exception:
                pass
            return False
        tablet_trade_state.update(
            window=window, queue=result_queue, cursor=cursor, pos=(int(x), int(y))
        )
        meta = {
            "level": None,
            "rarity": item.rarity or "normal",
            "corrupted": bool(item.corrupted),
            "unidentified": not bool(getattr(item, "identified", True)),
            "tablet": is_tablet,
            "base": True,
        }

        def worker() -> None:
            try:
                chaos, exalted = engine.price_rates()
                result = mod_checker.check(
                    text,
                    language=lang,
                    league=cfg.get("league", ""),
                    chaos_per_div=chaos,
                    exalted_per_div=exalted,
                    selected_filters=[],
                    meta=meta,
                    on_progress=result_queue.put,
                )
            except Exception as exc:
                print(f"Ошибка поиска в trade2: {exc}", file=sys.stderr)
                result = ModPriceResult(error="failed")
            result_queue.put(result)

        threading.Thread(
            target=worker, daemon=True, name="pricelens-tablet-trade"
        ).start()

        def poll() -> None:
            if tablet_trade_state.get("window") is not window:
                return
            drained = 0
            try:
                while True:
                    result = result_queue.get_nowait()
                    drained += 1
                    if tablet_trade_state.get("window") is not window:
                        return
                    partial = bool(getattr(result, "partial", False))
                    rows = list(getattr(result, "listings", []) or [])
                    try:
                        _title, price_text, _links = mod_texts(result)
                    except Exception:
                        price_text = ""
                    status = "" if rows or partial else (price_text or ("No listings found" if lang == "en" else "Ничего не найдено"))
                    total = int(getattr(result, "total", 0) or 0)
                    info = ""
                    if total > 0:
                        info = f"Listings: {total}" if lang == "en" else f"Лотов: {total}"
                    try:
                        window.update_content(
                            rows=rows,
                            status=status,
                            searching=partial,
                            search_url=str(getattr(result, "search_url", "") or ""),
                            info_line=info,
                        )
                        pos = tablet_trade_state.get("pos")
                        if pos:
                            window.set_geometry(pos[0], pos[1])
                    except Exception:
                        pass
            except queue.Empty:
                pass
            try:
                overlay.root.after(100, poll)
            except Exception:
                pass

        try:
            overlay.root.after(100, poll)
        except Exception:
            pass
        return True

    def close_kalguuran_listing() -> None:
        kalguuran_state["token"] = int(kalguuran_state.get("token") or 0) + 1
        listing = kalguuran_state.get("listing")
        kalguuran_state["listing"] = None
        kalguuran_state["queue"] = None
        if listing is not None:
            try:
                listing.close()
            except Exception:
                pass

    def kalguuran_listing_closed() -> None:
        kalguuran_state["listing"] = None
        kalguuran_state["queue"] = None

    def close_kalguuran_window() -> None:
        win = kalguuran_state.get("window")
        if win is not None:
            try:
                kalguuran_state["level"] = int(win.level)
            except Exception:
                pass
        kalguuran_state["window"] = None
        close_kalguuran_listing()
        if win is not None:
            try:
                win.close()
            except Exception:
                pass

    def kalguuran_window_closed() -> None:
        win = kalguuran_state.get("window")
        if win is not None:
            try:
                kalguuran_state["level"] = int(win.level)
            except Exception:
                pass
        kalguuran_state["window"] = None
        close_kalguuran_listing()

    def position_kalguuran_listing(listing=None) -> None:
        listing = listing or kalguuran_state.get("listing")
        win = kalguuran_state.get("window")
        if listing is None or win is None:
            return
        try:
            win.window.update_idletasks()
            gx = int(win.window.winfo_rootx())
            gy = int(win.window.winfo_rooty())
            gw = win.width_px()
            gh = win.height_px()
            lw = listing.width_px()
            lh = listing.height_px()
            from pricelens.screen import monitor_rect_for_point

            ml, mt, mw, mh = monitor_rect_for_point(gx + gw // 2, gy + min(240, gh // 2))
            x = gx + gw + 12
            if x + lw > ml + mw:
                x = gx - lw - 12
            if x < ml:
                x = max(ml, ml + mw - lw)
            y = max(mt, min(gy + 60, mt + mh - lh))
            listing.set_geometry(int(x), int(y))
        except Exception:
            pass

    def kalguuran_window_moved(_x=None, _y=None) -> None:
        position_kalguuran_listing()

    def position_kalguuran_window(win) -> None:
        try:
            from pricelens.screen import cursor_pos, monitor_rect_for_point

            cursor = cursor_pos()
            ml, mt, mw, mh = monitor_rect_for_point(cursor[0], cursor[1])
            w, h = win.width_px(), win.height_px()
            x = ml + max(0, (mw - w) // 2)
            y = mt + max(0, (mh - h) // 2)
            win.show_at(int(x), int(y))
        except Exception:
            try:
                win.show_at(100, 100)
            except Exception:
                pass

    def open_kalguuran_window() -> None:
        existing = kalguuran_state.get("window")
        if existing is not None:
            try:
                if existing.is_open():
                    existing.focus()
                    return
            except Exception:
                pass
            kalguuran_state["window"] = None
        lang = engine.language()
        try:
            win = KalguuranWindow(
                overlay.root,
                language=lang,
                level=kalguuran_state.get("level") or GEM_LEVEL,
                league=cfg.get("league", ""),
                on_search=start_kalguuran_search,
                on_close=kalguuran_window_closed,
                on_move=kalguuran_window_moved,
            )
        except Exception as exc:
            print(f"Не удалось открыть окно калгуурских камней: {exc}", file=sys.stderr)
            return
        position_kalguuran_window(win)
        kalguuran_state["window"] = win

    def start_kalguuran_search(gem, level) -> None:
        win = kalguuran_state.get("window")
        if win is None or not win.is_open():
            return
        close_kalguuran_listing()
        lang = engine.language()
        try:
            kalguuran_state["level"] = int(level)
        except (TypeError, ValueError):
            pass
        token = int(kalguuran_state.get("token") or 0) + 1
        kalguuran_state["token"] = token
        result_queue: queue.Queue = queue.Queue()
        try:
            listing = ListingWindow(
                overlay.root,
                language=lang,
                show_level=False,
                on_close=kalguuran_listing_closed,
                on_open_search=lambda: open_url(
                    str(getattr(kalguuran_state.get("listing"), "_search_url", "") or "")
                ),
                on_search=None,
            )
        except Exception as exc:
            print(f"Не удалось открыть ценник калгуурского камня: {exc}", file=sys.stderr)
            return
        try:
            listing.update_content(rows=[], searching=True)
        except Exception:
            pass
        kalguuran_state["listing"] = listing
        kalguuran_state["queue"] = result_queue
        position_kalguuran_listing(listing)
        listing.show()
        try:
            win.set_status(
                f"Ищу цену: {gem_display_name(gem, lang)}…"
                if lang == "ru"
                else f"Searching price: {gem_display_name(gem, lang)}…",
                active=True,
            )
        except Exception:
            pass

        def worker() -> None:
            try:
                chaos, exalted = engine.price_rates()
                result = search_kalguuran_gem(
                    mod_checker,
                    gem,
                    level=level,
                    language=lang,
                    league=cfg.get("league", ""),
                    chaos_per_div=chaos,
                    exalted_per_div=exalted,
                    on_progress=result_queue.put,
                )
            except Exception as exc:
                print(f"Ошибка поиска калгуурского камня в trade2: {exc}", file=sys.stderr)
                result = ModPriceResult(error="failed")
            result_queue.put(result)

        threading.Thread(target=worker, daemon=True, name="pricelens-kalguuran-search").start()

        def error_text(result) -> str:
            err = str(getattr(result, "error", "") or "")
            ru = lang == "ru"
            if err.startswith("rate_limited"):
                from pricelens.trade_client import format_rate_limit_wait, rate_limit_seconds

                seconds = rate_limit_seconds(err)
                if seconds > 0:
                    wait = format_rate_limit_wait(seconds, lang)
                    return (
                        f"Лимит запросов trade2 — попробуйте через {wait}"
                        if ru
                        else f"Trade2 rate limit — try again in {wait}"
                    )
                return (
                    "Лимит запросов trade2 — попробуйте позже"
                    if ru
                    else "Trade2 rate limit — try again later"
                )
            if err == "unresolved_item" or int(getattr(result, "total", 0) or 0) <= 0:
                return "Ничего не найдено" if ru else "No listings found"
            return "Не удалось проверить цену" if ru else "Price check failed"

        def poll() -> None:
            if kalguuran_state.get("token") != token or kalguuran_state.get("listing") is not listing:
                return
            done = False
            try:
                while True:
                    result = result_queue.get_nowait()
                    if kalguuran_state.get("token") != token or kalguuran_state.get("listing") is not listing:
                        return
                    partial = bool(getattr(result, "partial", False))
                    rows = list(getattr(result, "listings", []) or [])
                    status = "" if (rows or partial) else error_text(result)
                    total = int(getattr(result, "total", 0) or 0)
                    info = ""
                    if total > 0:
                        info = f"Лотов: {total}" if lang == "ru" else f"Listings: {total}"
                    try:
                        listing.update_content(
                            rows=rows,
                            status=status,
                            searching=partial,
                            search_url=str(getattr(result, "search_url", "") or ""),
                            info_line=info,
                        )
                        position_kalguuran_listing(listing)
                    except Exception:
                        pass
                    if not partial:
                        done = True
                        if rows:
                            message = (
                                f"Найдено предложений: {len(rows)}"
                                if lang == "ru"
                                else f"Listings found: {len(rows)}"
                            )
                        else:
                            message = status or ("Ничего не найдено" if lang == "ru" else "No listings found")
                        try:
                            win.set_status(message, active=False)
                        except Exception:
                            pass
            except queue.Empty:
                pass
            if done:
                return
            try:
                overlay.root.after(100, poll)
            except Exception:
                pass

        try:
            overlay.root.after(100, poll)
        except Exception:
            pass

    def scan_clipboard_name(cursor, now, quick: bool = False) -> bool:
        """Прочитать название предмета из буфера (Ctrl+C) и найти его в локальном словаре."""
        try:
            clipboard_text = fetch_item_text(
                timeout=CLIPBOARD_READ_TIMEOUT, restore=True
            )
        except Exception as exc:
            print(f"Ошибка чтения предмета из буфера: {exc}", file=sys.stderr)
            clipboard_text = None
        raw_text = clipboard_text or ""
        language = cfg.get("game_language", "ru")
        item_id = match_clipboard_item(
            raw_text,
            engine.dictionary,
            cfg["fuzzy_threshold"],
            base_types=base_types,
            language=language,
        )
        if not item_id:
            return False
        item = parse_item_text(raw_text)
        if quick:
            scanned_name = quick_scan_log_name(item, engine.name(item_id, language) or item_id)
            print(f"Быстрый скан: {scanned_name}", file=sys.stderr)
        if quick and item is not None and trial_for_item(item) is not None:
            error_result = open_mod_menu(raw_text, auto_search=True)
            if error_result is not None:
                show_mod_plate(error_result, cursor, now)
            return True
        is_gem = item is not None and (
            item.rarity == "gem"
            or find_gem(item.base_type) is not None
            or find_gem(item.name) is not None
        )
        if item is not None and (is_gem or item.rarity in ("normal", "magic", "rare", "unique")):
            if not engine.in_snapshot(item_id):
                en_name, en_base = resolve_names(item, base_types, language)
                if en_name or en_base:
                    return open_tablet_trade_window(raw_text, item, cursor, now)
        return show_known_item(item_id, None, None, cursor, now)

    def scan_and_show(cursor, now, quick: bool = False) -> bool:
        """Прочитать название из буфера (Ctrl+F), при неудаче — OCR области вокруг курсора."""
        if scan_clipboard_name(cursor, now, quick=quick):
            return True
        try:
            capture_offset = tuple(int(v) for v in (cfg.get("capture_offset") or (0, -550)))
        except (TypeError, ValueError):
            capture_offset = (0, -550)
        frame, (left, top) = capture_around_cursor(
            cursor, tuple(cfg["capture_size"]), capture_offset
        )
        own_rect = None
        if state["shown"] and state["plate"] is not None:
            own_rect = (
                state["plate"][0] - left,
                state["plate"][1] - top,
                state["plate"][2],
                state["plate"][3],
            )
        found, lines = scan_frame(
            frame,
            cfg.get("game_language", "ru"),
            ocr_scale,
            engine.dictionary,
            cfg["fuzzy_threshold"],
            own_rect=own_rect,
        )
        shown_now = False
        item_id = None
        text = None
        if found:
            item_id = found[0]
            if quick:
                lang = cfg.get("game_language", "ru")
                scanned_name = engine.name(item_id, lang) or item_id
                print(f"Быстрый скан: {scanned_name}", file=sys.stderr)
            trial = trial_for_item_id(item_id) if isinstance(item_id, str) else None
            if quick and trial:
                lang = cfg.get("game_language", "ru")
                base_name = engine.name(item_id, lang)
                if base_name:
                    if str(lang).lower().startswith("en"):
                        raw_text = f"Rarity: Currency\n{base_name}\n"
                    else:
                        raw_text = f"Редкость: Валюта\n{base_name}\n"
                    error_result = open_mod_menu(raw_text, auto_search=True)
                    if error_result is not None:
                        show_mod_plate(error_result, cursor, now)
                    return True
            text = engine.plate_text(item_id)
            jewel_entry = jewel_by_item_id(item_id) if isinstance(item_id, str) else None
            if (
                quick
                and isinstance(item_id, str)
                and trial is None
                and (item_id.startswith("base-") or jewel_entry is not None)
                and not engine.price_text(item_id)
            ):
                lang = cfg.get("game_language", "ru")
                raw_text = None
                if jewel_entry is not None:
                    raw_text = jewel_item_text(jewel_entry, lang)
                else:
                    base_name = engine.name(item_id, lang)
                    if base_name:
                        gem = gem_by_item_id(item_id) or find_gem(base_name)
                        normal = "tablet" in item_id or "waystone" in item_id
                        if gem is not None:
                            if str(lang).lower().startswith("en"):
                                item_class = "Support Gems" if gem.is_support else "Skill Gems"
                                raw_text = f"Item Class: {item_class}\nRarity: Gem\n{gem.name_en}"
                            else:
                                item_class = "Камни поддержки" if gem.is_support else "Камни умений"
                                raw_text = f"Класс предмета: {item_class}\nРедкость: Камень\n{gem.name_ru}"
                        elif str(lang).lower().startswith("en"):
                            raw_text = f"Rarity: {'Normal' if normal else 'Rare'}\n{base_name}"
                        else:
                            raw_text = f"Редкость: {'Обычный' if normal else 'Редкий'}\n{base_name}"
                if raw_text:
                    item = parse_item_text(raw_text)
                    if item is not None:
                        en_name, en_base = resolve_names(item, base_types, lang)
                        if en_name or en_base:
                            return open_tablet_trade_window(raw_text, item, cursor, now)
            if text:
                bbox = tooltip_bbox(found[1], lines)
                new_anchor = (bbox[0] + left, bbox[1] + top, bbox[2], bbox[3])
                new_title = (found[1][0] + left, found[1][1] + top, found[1][2], found[1][3])
                shown_now = show_known_item(
                    item_id, new_anchor, new_title, cursor, now
                )
        if cfg.get("debug"):
            title_crop = None
            if found:
                x, y, w, h = found[1]
                title_crop = frame.crop((max(0, x - 4), max(0, y - 4), x + w + 4, y + h + 4))
            save_debug(frame, found[1] if found else None, title_crop, item_id, text, PROJECT_ROOT / "debug")
        return shown_now

    def configure_hotkey() -> None:
        if settings_state.get("window") is not None:
            listener.stop()
            mod_listener.stop()
            kalguuran_listener.stop()
            scan_event.clear()
            mod_event.clear()
            kalguuran_event.clear()
            return
        mode = cfg.get("scan_mode", "hotkey")
        if mode != "hotkey":
            listener.stop()
            scan_event.clear()
        else:
            spec = normalize_hotkey(str(cfg.get("scan_hotkey") or "")) or "Ctrl+F"
            parsed = parse_hotkey(spec)
            if not parsed or not listener.start(parsed[0], parsed[1]):
                if not parsed:
                    print(f"Некорректная горячая клавиша в настройках: {spec}", file=sys.stderr)
            elif listener.spec == spec:
                print(f"Сканирование по кнопке: {spec}", file=sys.stderr)
        mod_spec = normalize_hotkey(str(cfg.get("mod_scan_hotkey") or "")) or "Ctrl+Alt+F"
        mod_parsed = parse_hotkey(mod_spec)
        if not mod_parsed or not mod_listener.start(mod_parsed[0], mod_parsed[1]):
            if not mod_parsed:
                print(f"Некорректная клавиша прайс-чека модов в настройках: {mod_spec}", file=sys.stderr)
        elif mod_listener.spec == mod_spec:
            print(f"Прайс-чек модов по кнопке: {mod_spec}", file=sys.stderr)
        kal_spec = normalize_hotkey(str(cfg.get("kalguuran_hotkey") or ""))
        if not kal_spec:
            kalguuran_listener.stop()
            kalguuran_event.clear()
        else:
            kal_parsed = parse_hotkey(kal_spec)
            if not kal_parsed or not kalguuran_listener.start(kal_parsed[0], kal_parsed[1]):
                if not kal_parsed:
                    print(
                        f"Некорректная клавиша окна калгуурских камней в настройках: {kal_spec}",
                        file=sys.stderr,
                    )
            elif kalguuran_listener.spec == kal_spec:
                print(f"Калгуурские камни по кнопке: {kal_spec}", file=sys.stderr)

    def on_hotkey_error(code: int) -> None:
        text = hotkey_error_text(code)
        print(f"Горячая клавиша не назначена: {text}", file=sys.stderr)
        if tray is not None:
            try:
                tray.notify("PriceLens", f"{text}. Назначьте другую клавишу в настройках.")
            except Exception:
                pass

    def game_is_active() -> bool:
        return is_game_foreground(game_title)

    listener = HotkeyListener(
        on_press=scan_event.set,
        on_error=on_hotkey_error,
        is_active=game_is_active,
    )
    mod_listener = HotkeyListener(
        on_press=mod_event.set,
        on_error=on_hotkey_error,
        hotkey_id=0x504D,
        is_active=game_is_active,
    )
    kalguuran_listener = HotkeyListener(
        on_press=kalguuran_event.set,
        on_error=on_hotkey_error,
        hotkey_id=0x504E,
        is_active=game_is_active,
    )

    def set_scan_hotkey(spec: str) -> bool:
        norm = normalize_hotkey(spec)
        if not norm:
            return False
        other = normalize_hotkey(str(cfg.get("mod_scan_hotkey") or "")) or "Ctrl+Alt+F"
        kal = normalize_hotkey(str(cfg.get("kalguuran_hotkey") or ""))
        if norm == other or (kal and norm == kal):
            return False
        cfg["scan_hotkey"] = norm
        save_config(config_file, cfg)
        configure_hotkey()
        return True

    def set_mod_scan_hotkey(spec: str) -> bool:
        norm = normalize_hotkey(spec)
        if not norm:
            return False
        other = normalize_hotkey(str(cfg.get("scan_hotkey") or "")) or "Ctrl+F"
        kal = normalize_hotkey(str(cfg.get("kalguuran_hotkey") or ""))
        if norm == other or (kal and norm == kal):
            return False
        cfg["mod_scan_hotkey"] = norm
        save_config(config_file, cfg)
        configure_hotkey()
        return True

    def set_kalguuran_hotkey(spec: str) -> bool:
        raw = str(spec or "").strip()
        if not raw:
            cfg["kalguuran_hotkey"] = ""
            save_config(config_file, cfg)
            configure_hotkey()
            return True
        norm = normalize_hotkey(raw)
        if not norm:
            return False
        scan = normalize_hotkey(str(cfg.get("scan_hotkey") or "")) or "Ctrl+F"
        mod = normalize_hotkey(str(cfg.get("mod_scan_hotkey") or "")) or "Ctrl+Alt+F"
        if norm in (scan, mod):
            return False
        cfg["kalguuran_hotkey"] = norm
        save_config(config_file, cfg)
        configure_hotkey()
        return True

    def set_refresh_interval(minutes) -> None:
        engine.set_refresh_minutes(minutes)
        cfg["refresh_minutes"] = engine.refresh_minutes
        save_config(config_file, cfg)
        print(f"Автообновление цен: {interval_text(engine.refresh_minutes)}", file=sys.stderr)

    def set_updates_enabled(enabled: bool) -> None:
        nonlocal updater
        cfg["update_enabled"] = bool(enabled)
        save_config(config_file, cfg)
        if not frozen:
            return
        if enabled and updater is None:
            updater = create_updater()
            updater.start()
        elif not enabled and updater is not None:
            updater.stop()
            updater = None
            update_flag["available"] = False
            update_flag["latest"] = ""
            update_flag["status_text"] = ""
            update_flag["busy"] = False
            if tray is not None:
                tray.set_update_state(None, "", False)
        if tray is not None:
            tray.refresh_menu()

    def set_game_language(language: str) -> None:
        if language not in GAME_LANGUAGES:
            return
        cfg["game_language"] = language
        save_config(config_file, cfg)
        print(f"Язык игры: {language}", file=sys.stderr)

    def set_league(league: str) -> None:
        league = str(league or "").strip()
        if not league or league == cfg.get("league"):
            return
        cfg["league"] = league
        save_config(config_file, cfg)
        engine.set_league(league)
        print(f"Лига: {league}", file=sys.stderr)
        request_price_refresh()

    def request_leagues() -> None:
        if leagues_state["leagues"] or leagues_state["loading"]:
            return
        leagues_state["loading"] = True

        def worker() -> None:
            try:
                leagues = fetch_leagues()
            except Exception:
                leagues = []
            finally:
                leagues_state["loading"] = False
            if leagues:
                leagues_state["leagues"] = leagues
                print("Список лиг poe.ninja загружен", file=sys.stderr)

        threading.Thread(target=worker, daemon=True).start()

    def open_url(url: str) -> None:
        try:
            import webbrowser

            webbrowser.open(url)
        except Exception:
            pass

    def settings_state_snapshot() -> dict:
        try:
            fetched_at = engine.plate_data().get("fetched_at") or 0.0
        except Exception:
            fetched_at = 0.0
        return {
            "mode": "hotkey",
            "hotkey": normalize_hotkey(str(cfg.get("scan_hotkey") or "")) or "Ctrl+F",
            "mod_hotkey": normalize_hotkey(str(cfg.get("mod_scan_hotkey") or "")) or "Ctrl+Alt+F",
            "kalguuran_hotkey": normalize_hotkey(str(cfg.get("kalguuran_hotkey") or "")) or "",
            "league": cfg.get("league", ""),
            "leagues": list(leagues_state.get("leagues") or []),
            "fetched_at": fetched_at,
            "refresh_minutes": cfg.get("refresh_minutes", 10),
            "game_language": cfg.get("game_language", "ru"),
            "updates_enabled": bool(cfg.get("update_enabled", True)),
            "update_check_minutes": cfg.get("update_check_minutes", 60),
            "version": display_version(),
            "update_available": bool(update_flag.get("available")),
            "latest_version": update_flag.get("latest") or "",
            "update_status": update_flag.get("status_text") or "",
            "update_busy": bool(update_flag.get("busy")),
            "prices_busy": bool(price_refresh_state.get("busy")),
            "prices_message": price_refresh_state.get("message") or "",
            "prices_seq": int(price_refresh_state.get("seq") or 0),
        }

    def settings_closed() -> None:
        settings_state["window"] = None
        configure_hotkey()

    def open_settings_window() -> None:
        existing = settings_state.get("window")
        if existing is not None:
            existing.focus()
            return
        listener.stop()
        mod_listener.stop()
        kalguuran_listener.stop()
        scan_event.clear()
        mod_event.clear()
        kalguuran_event.clear()
        request_leagues()
        try:
            win = SettingsWindow(
                overlay.root,
                get_state=settings_state_snapshot,
                on_hotkey_change=set_scan_hotkey,
                on_mod_hotkey_change=set_mod_scan_hotkey,
                on_kalguuran_hotkey_change=set_kalguuran_hotkey,
                on_game_language_change=set_game_language,
                on_league_change=set_league,
                on_refresh_prices=request_price_refresh,
                on_refresh_interval_change=set_refresh_interval,
                on_check_updates=request_check if frozen else None,
                on_apply_update=request_update if frozen else None,
                on_toggle_updates=set_updates_enabled,
                on_open_url=open_url,
                on_close=settings_closed,
                version=display_version(),
                changelog_path=PROJECT_ROOT / "CHANGELOG.md",
                logo_path=PROJECT_ROOT / "assets" / "logo.png",
            )
        except Exception as exc:
            print(f"Не удалось открыть окно настроек: {exc}", file=sys.stderr)
            configure_hotkey()
            return
        settings_state["window"] = win

    def mod_texts(result) -> tuple[str, str, list[str]]:
        en = engine.language() == "en"
        item = result.item
        title = "PriceLens"
        if item is not None:
            if item.is_unique:
                title = item.name or item.base_type or "PriceLens"
            else:
                title = item.base_type or item.name or "PriceLens"
        if result.price_div is not None and result.price_div > 0:
            price_text = engine.price_text_div(result.price_div) or ("Price not found" if en else "Цена не найдена")
        else:
            err = str(result.error or "")
            if err == "not_item":
                price_text = "Not an item in clipboard" if en else "В буфере не текст предмета"
            elif err == "no_clipboard":
                price_text = "Could not copy the item" if en else "Не удалось скопировать предмет"
            elif err.startswith("rate_limited"):
                from pricelens.trade_client import format_rate_limit_wait, rate_limit_seconds

                seconds = rate_limit_seconds(err)
                if seconds > 0:
                    wait = format_rate_limit_wait(seconds, "en" if en else "ru")
                    price_text = (
                        f"Trade2 rate limit — try again in {wait}"
                        if en
                        else f"Лимит запросов trade2 — попробуйте через {wait}"
                    )
                else:
                    price_text = (
                        "Trade2 rate limit — try again later"
                        if en
                        else "Лимит запросов trade2 — попробуйте позже"
                    )
            elif err == "no_mods":
                price_text = "No mods to select" if en else "Моды для выбора не найдены"
            elif err in ("unresolved_item", "not_found") or result.total == 0:
                price_text = "Price not found" if en else "Цена не найдена"
            else:
                price_text = "Price check failed" if en else "Не удалось проверить цену"
        links: list[str] = []
        if item is not None and result.total > 0:
            if en:
                links.append(f"Listings: {result.total}")
                if result.total_mods:
                    links.append(f"Mods matched: {result.matched_mods}/{result.total_mods}")
                if result.plan == "base":
                    links.append("Similar items without mods")
            else:
                links.append(f"Лотов: {result.total}")
                if result.total_mods:
                    links.append(f"Модов распознано: {result.matched_mods}/{result.total_mods}")
                if result.plan == "base":
                    links.append("Похожие предметы без модов")
        return title, price_text, links

    def show_mod_plate(result, cursor, now) -> None:
        title, price_text, links = mod_texts(result)
        currency = engine.price_currency_div(result.price_div) if result.price_div else None
        icon = cache_dir / "icons" / f"{currency}.webp" if currency else None
        overlay.show(
            format_label(title, price_text),
            None,
            cursor,
            detail=cfg.get("league", ""),
            links=links,
            icon=icon,
            version=display_version(),
            update_available=update_flag["available"],
        )
        state["shown"] = True
        state["mod_shown"] = True
        state["shown_pos"] = cursor
        state["plate_cursor"] = cursor
        state["last_seen"] = now
        state["plate"] = (overlay.x, overlay.y, overlay.width, overlay.height)

    def mod_window_closed() -> None:
        mod_menu_state["window"] = None

    def close_mod_menu() -> None:
        window = mod_menu_state.get("window")
        mod_menu_state["window"] = None
        if window is not None:
            try:
                window.close()
            except Exception:
                pass

    def start_mod_menu_check(window, item_text: str, language: str, league: str, filters, meta=None) -> None:
        selected_ids: set[str] = set()
        stat_values: dict[str, dict] = {}
        for entry in filters or []:
            stat_id = str((entry or {}).get("stat_id") or "")
            if not stat_id:
                continue
            selected_ids.add(stat_id)
            low = (entry or {}).get("min")
            high = (entry or {}).get("max")
            if low is not None or high is not None:
                stat_values[stat_id] = {"min": low, "max": high}

        def worker() -> None:
            try:
                chaos, exalted = engine.price_rates()
                result = mod_checker.check(
                    item_text,
                    language=language,
                    league=league,
                    chaos_per_div=chaos,
                    exalted_per_div=exalted,
                    selected_filters=filters,
                    meta=meta,
                    on_progress=window.post_result,
                )
            except Exception as exc:
                print(f"Ошибка прайс-чека модов: {exc}", file=sys.stderr)
                result = ModPriceResult(error="failed")
            window.post_result(result)

        threading.Thread(target=worker, daemon=True, name="pricelens-mod-menu-check").start()

    def open_mod_menu(text: str, auto_search: bool = False) -> ModPriceResult | None:
        close_tablet_trade_window()
        close_mod_menu()
        item = parse_item_text(text)
        if item is None:
            return ModPriceResult(error="not_item")
        lang = engine.language()
        trial = trial_for_item(item)
        trial_rows_initial = None
        trial_status = ""
        trial_searching = False
        if trial:
            trial_rows_initial = trial_rows_for(trial, None, lang)
            trial_status = "Загрузка цен…" if lang == "ru" else "Loading prices…"
            trial_searching = True
        jewel_choices = jewel_choices_for_item(item)
        if jewel_choices:
            # Подробный прайс-чек базы самоцвета с несколькими униками:
            # сначала выбираем конкретный уникальный самоцвет в выпадающем окне.
            def on_jewel_select(jewel) -> None:
                jewel_text = jewel_item_text(jewel, lang)
                open_mod_menu(jewel_text, auto_search=True)

            open_jewel_choice_window(jewel_choices, cursor_pos(), lang, on_jewel_select)
            return None
        options = build_mod_options(item, mod_stats, lang)
        plans = build_query_plans(item, mod_stats, base_types, lang, selected_stat_ids=set())
        if not plans and not item.is_unique:
            return ModPriceResult(item=item, total_mods=len(item.mods), error="unresolved_item")
        if not plans and item.is_unique:
            from pricelens.mod_pricing import fallback_unique_plans

            plans = fallback_unique_plans(item, base_types, lang)
        language_cfg = cfg.get("game_language", "ru")
        league = cfg.get("league", "")
        title = mod_menu_title(item)
        if item.is_unique and item.base_type:
            subtitle = f"{item.name} · {item.base_type}" if item.name and item.name != item.base_type else item.base_type
        else:
            subtitle = item.name or ""
        is_tablet = (
            resolve_category(item) == "map.tablet"
            or getattr(item, "uses_remaining", None) is not None
        )
        item_meta = {
            "level": item.item_level,
            "rarity": item.rarity or "rare",
            "corrupted": bool(item.corrupted),
            "unidentified": not bool(getattr(item, "identified", True)),
            "tablet": is_tablet,
        }
        weapon_dps = item.weapon_dps()
        if weapon_dps:
            item_meta["weapon"] = weapon_dps

        def on_search(filters, meta=None) -> None:
            window = mod_menu_state.get("window")
            if window is None:
                return
            start_mod_menu_check(
                window,
                text,
                language_cfg,
                league,
                filters,
                meta or item_meta,
            )

        def price_text_fn(result) -> str:
            if result.price_div is None:
                return ""
            return engine.price_text_div(result.price_div) or ""

        def info_text_fn(result) -> str:
            from pricelens.mod_menu import default_info_text

            return default_info_text(result, lang)

        if state["shown"]:
            overlay.hide()
        reset_show()
        state["cursor"] = None
        state["scanned_pos"] = None
        state["attempts"] = 0
        scan_event.clear()
        try:
            window = ModMenuWindow(
                overlay.root,
                title=title,
                subtitle=subtitle,
                language=lang,
                options=options,
                on_search=on_search,
                on_close=mod_window_closed,
                on_open_url=open_url,
                price_text_fn=price_text_fn,
                info_text_fn=info_text_fn,
                cursor=cursor_pos(),
                version=display_version(),
                item_meta=item_meta,
                auto_search=auto_search,
                trial_rows=trial_rows_initial,
                trial_status=trial_status,
                trial_searching=trial_searching,
            )
        except Exception as exc:
            print(f"Не удалось открыть меню модов: {exc}", file=sys.stderr)
            return ModPriceResult(item=item, error="failed")
        mod_menu_state["window"] = window
        if trial:
            def trial_worker() -> None:
                snapshot = None
                try:
                    snapshot = get_unique_prices(league, cache_dir, UNIQUE_PRICE_CATEGORIES)
                except Exception as exc:
                    print(f"Ошибка загрузки цен уникальных предметов poe.ninja: {exc}", file=sys.stderr)
                    snapshot = None
                rows_now = trial_rows_for(trial, snapshot, lang)
                found = any(row.get("found") for row in rows_now)
                if found:
                    status = ""
                else:
                    status = "Цены poe.ninja недоступны" if lang == "ru" else "poe.ninja prices unavailable"
                if mod_menu_state.get("window") is window:
                    window.post_trial_rows(rows_now, status=status, searching=False)

            threading.Thread(target=trial_worker, daemon=True, name="pricelens-trial-uniques").start()
        return None

    def start_mod_capture() -> None:
        if mod_busy.is_set():
            return
        mod_busy.set()

        def worker() -> None:
            text = None
            try:
                text = fetch_item_text()
            except Exception as exc:
                print(f"Ошибка копирования предмета: {exc}", file=sys.stderr)
                text = None
            finally:
                mod_busy.clear()
            if not text:
                with mod_lock:
                    mod_error_pending["data"] = "no_clipboard"
                return
            with mod_lock:
                mod_menu_pending["data"] = text

        threading.Thread(target=worker, daemon=True, name="pricelens-mod-capture").start()

    def tick() -> None:
        if quit_event.is_set():
            print("Остановка по команде из трея", file=sys.stderr)
            overlay.stop()
            return
        fast = False
        hotkey_active = False
        started = time.monotonic() * 1000.0
        now = started
        try:
            if settings_request.is_set():
                settings_request.clear()
                open_settings_window()
            if settings_state.get("window") is not None:
                close_tablet_trade_window()
                close_mod_menu()
                close_kalguuran_window()
                if state["shown"]:
                    overlay.hide()
                reset_show()
                state["cursor"] = None
                state["scanned_pos"] = None
                state["attempts"] = 0
                scan_event.clear()
                mod_event.clear()
                kalguuran_event.clear()
                return
            if mod_menu_state.get("window") is not None:
                close_tablet_trade_window()
                if state["shown"]:
                    overlay.hide()
                reset_show()
                state["cursor"] = None
                state["scanned_pos"] = None
                state["attempts"] = 0
                scan_event.clear()
                mod_event.clear()
                kalguuran_event.clear()
                return
            if kalguuran_request.is_set():
                kalguuran_request.clear()
                open_kalguuran_window()
            mode = cfg.get("scan_mode", "hotkey")
            if state.get("mode") != mode:
                if state["shown"]:
                    overlay.hide()
                reset_show()
                state["cursor"] = None
                state["scanned_pos"] = None
                state["attempts"] = 0
                scan_event.clear()
                mod_event.clear()
                state["mode"] = mode
            if not is_game_foreground(game_title):
                close_tablet_trade_window()
                if state["shown"]:
                    overlay.hide()
                reset_show()
                state["cursor"] = None
                state["scanned_pos"] = None
                state["attempts"] = 0
                scan_event.clear()
                mod_event.clear()
                kalguuran_event.clear()
                return
            cursor = cursor_pos()
            if tablet_trade_state.get("window") is not None:
                start_cursor = tablet_trade_state.get("cursor")
                if start_cursor is not None and should_hide_on_move(
                    True, cursor, start_cursor, hide_distance
                ):
                    close_tablet_trade_window()
            if mode == "hotkey":
                fast = True
                hotkey_active = True
                if kalguuran_event.is_set():
                    kalguuran_event.clear()
                    open_kalguuran_window()
                    return
                if should_hide_on_move(state["shown"], cursor, state.get("shown_pos"), hide_distance):
                    overlay.hide()
                    reset_show()
                with mod_lock:
                    menu_text = mod_menu_pending["data"]
                    mod_menu_pending["data"] = None
                    mod_error = mod_error_pending["data"]
                    mod_error_pending["data"] = None
                if menu_text:
                    error_result = open_mod_menu(menu_text, auto_search=True)
                    if error_result is not None:
                        show_mod_plate(error_result, cursor, now)
                    return
                if mod_error:
                    show_mod_plate(ModPriceResult(error=str(mod_error)), cursor, now)
                    return
                mod_triggered = False
                if mod_event.is_set():
                    mod_event.clear()
                    if not mod_busy.is_set():
                        en = engine.language() == "en"
                        overlay.show(
                            format_label("PriceLens", "Checking price…" if en else "Ищу цену…"),
                            None,
                            cursor,
                            detail=cfg.get("league", ""),
                            links=[],
                            version=display_version(),
                            update_available=update_flag["available"],
                        )
                        state["shown"] = True
                        state["mod_shown"] = True
                        state["shown_pos"] = cursor
                        state["plate_cursor"] = cursor
                        state["last_seen"] = now
                        state["plate"] = (overlay.x, overlay.y, overlay.width, overlay.height)
                        start_mod_capture()
                        mod_triggered = True
                if not scan_event.is_set():
                    return
                scan_event.clear()
                if mod_triggered:
                    return
                close_tablet_trade_window()
                if not scan_and_show(cursor, now, quick=True):
                    if state["shown"]:
                        overlay.hide()
                    reset_show()
                return
            action, fast = hover_step(state, cursor, now, hover_settle_ms, hide_distance, retry_ms)
            if action == "hide":
                overlay.hide()
                return
            if action != "scan":
                return
            if not scan_and_show(cursor, now):
                if should_hide(state["shown"], state["last_seen"], now, cfg["tooltip_absence_ms"]):
                    overlay.hide()
                    reset_show()
        except Exception as exc:
            print(f"Ошибка в цикле оверлея: {exc}", file=sys.stderr)
        finally:
            if quit_event.is_set():
                overlay.stop()
            else:
                tick_budget = max(0.0, float(cfg.get("poll_ms", 150)) - (time.monotonic() * 1000.0 - started))
                if hotkey_active:
                    base_delay = hotkey_poll_ms
                else:
                    base_delay = fast_poll_ms if (fast or state["shown"] or cfg.get("debug")) else idle_poll_ms
                delay = max(10, int(min(base_delay, tick_budget)))
                overlay.root.after(delay, tick)

    frozen = bool(getattr(sys, "frozen", False))
    updates_enabled = frozen and bool(cfg.get("update_enabled", True))
    updater = None
    tray = None
    logged_update = {"version": None, "error": None}
    price_refresh_state = {"busy": False, "seq": 0, "message": ""}

    def on_update_state(update_state: dict) -> None:
        presentation = update_tray_presentation(update_state)
        if tray is not None:
            tray.set_update_state(**presentation)
        status = update_state.get("status")
        latest = update_state.get("latest")
        version = getattr(latest, "version", None) if latest is not None else None
        update_flag["available"] = bool(version and version != __version__)
        update_flag["latest"] = version or ""
        update_flag["status_text"] = presentation.get("status_text", "")
        update_flag["busy"] = bool(presentation.get("busy"))
        if status == "available" and version and version != logged_update["version"]:
            logged_update["version"] = version
            print(f"Доступно обновление PriceLens v{version}", file=sys.stderr)
        if status == "error":
            error = str(update_state.get("error") or "")
            if error and error != logged_update["error"]:
                logged_update["error"] = error
                print(f"Не удалось установить обновление: {error}", file=sys.stderr)

    def request_check() -> None:
        if updater is not None:
            updater.check_async()

    def request_update() -> None:
        if updater is not None:
            updater.apply_async(quit_event.set)

    def request_price_refresh() -> None:
        if price_refresh_state["busy"]:
            return
        price_refresh_state["busy"] = True
        price_refresh_state["message"] = ""

        def worker() -> None:
            try:
                ok = engine.refresh_now()
            except Exception:
                ok = False
            if ok:
                when = format_updated_at(engine.plate_data().get("fetched_at"))
                message = f"Цены обновлены{f' в {when}' if when else ''}"
            else:
                message = "Не удалось обновить цены"
            print(message, file=sys.stderr)
            price_refresh_state["message"] = message
            price_refresh_state["busy"] = False
            price_refresh_state["seq"] += 1
            if tray is not None:
                try:
                    tray.notify("PriceLens", message)
                except Exception:
                    pass

        threading.Thread(target=worker, daemon=True, name="pricelens-price-refresh").start()

    def create_updater() -> UpdateManager:
        return UpdateManager(
            current_version=__version__,
            repo=cfg.get("update_repo") or DEFAULT_REPO,
            app_dir=Path(sys.executable).resolve().parent,
            exe_name=Path(sys.executable).name,
            token=resolve_update_token(cfg),
            check_interval_minutes=cfg.get("update_check_minutes", 60),
            on_state=on_update_state,
            parent_pid=os.getpid(),
        )

    tray = Tray(
        PROJECT_ROOT / "assets" / "app.png",
        quit_event.set,
        on_check_updates=request_check if frozen else None,
        on_apply_update=request_update if frozen else None,
        on_refresh_prices=request_price_refresh,
        on_open_settings=settings_request.set,
        on_open_kalguuran=kalguuran_request.set,
        is_updates_enabled=lambda: bool(cfg.get("update_enabled", True)),
    )
    if not tray.start():
        print("Трей-иконка недоступна", file=sys.stderr)
    configure_hotkey()
    if updates_enabled:
        updater = create_updater()
        updater.start()
    overlay.root.after(cfg["poll_ms"], tick)
    try:
        overlay.run()
    finally:
        window = settings_state.get("window")
        if window is not None:
            try:
                window.close()
            except Exception:
                pass
        close_tablet_trade_window()
        close_mod_menu()
        close_kalguuran_window()
        listener.stop()
        mod_listener.stop()
        kalguuran_listener.stop()
        if updater is not None:
            updater.stop()
        engine.stop()
        tray.stop()
