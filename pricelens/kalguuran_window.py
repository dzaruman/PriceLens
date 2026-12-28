"""Отдельное окно «Калгуурские камни»: список умений/поддержек и поиск по trade2."""

from __future__ import annotations

from pricelens.kalguuran_gems import (
    GEM_LEVEL,
    GEM_LEVEL_MAX,
    GEM_LEVEL_MIN,
    KALGUURAN_SKILL_GEMS,
    KALGUURAN_SUPPORT_GEMS,
    gem_display_name,
    normalize_gem_level,
)
from pricelens.mod_menu import (
    BG_KEY,
    BG_PANEL,
    BODY_FG,
    C_CARD_LINE,
    C_DARK,
    C_GOLD,
    C_GOLD_BRIGHT,
    C_SEP,
    FG_TEXT,
    FONT_FAMILY,
    FONT_FAMILY_SEMIBOLD,
    MUTED_FG,
    NAME_FG,
)

WIDTH = 620
HEIGHT = 760
TITLE_H = 52
TOOLBAR_H = 64
FOOTER_H = 38
LIST_TOP = TITLE_H + TOOLBAR_H
ROW_H = 36
SECTION_H = 34
SEARCH_BTN_W = 86
SEARCH_BTN_H = 26

_TEXT = {
    "ru": {
        "title": "Калгуурские камни",
        "sub": "Рунотворчество · Expedition",
        "level_label": "Уровень камня",
        "level_note_1": "Применяется к камням умений.",
        "level_note_2": "У камней поддержки уровня нет.",
        "skills": "Камни умений",
        "supports": "Камни поддержки",
        "supports_note": "уровень не применяется",
        "search": "Найти",
        "idle": "Выберите камень и нажмите «Найти»",
        "league": "Лига: {league}",
        "searching": "Ищу цену: {name}…",
    },
    "en": {
        "title": "Kalguuran Gems",
        "sub": "Runecrafting · Expedition",
        "level_label": "Gem Level",
        "level_note_1": "Applies to skill gems.",
        "level_note_2": "Support gems have no level.",
        "skills": "Skill Gems",
        "supports": "Support Gems",
        "supports_note": "level not applied",
        "search": "Search",
        "idle": "Pick a gem and press “Search”",
        "league": "League: {league}",
        "searching": "Searching price: {name}…",
    },
}


class KalguuranWindow:
    """Окно со списком калгуурских камней, выбором уровня и кнопками поиска."""

    WIDTH = WIDTH
    HEIGHT = HEIGHT

    def __init__(
        self,
        parent,
        language: str = "ru",
        level=GEM_LEVEL,
        league: str = "",
        on_search=None,
        on_close=None,
        on_move=None,
    ) -> None:
        import tkinter as tk

        self._tk = tk
        self._parent = parent
        self._language = "en" if str(language or "").strip().lower().startswith("en") else "ru"
        self._text = _TEXT[self._language]
        self._level = normalize_gem_level(level)
        self._league = str(league or "")
        self._on_search = on_search
        self._on_close = on_close
        self._on_move = on_move
        self._closed = False
        self._drag = None
        self._top_index = 0
        self._status = self._text["idle"]
        self._status_active = False
        self._hit_regions: list = []
        self._visible_rows: list = []

        self._scale = self._detect_scale(parent)
        try:
            screen_w = float(parent.winfo_screenwidth())
            screen_h = float(parent.winfo_screenheight())
            max_scale = min((screen_w - 24.0) / WIDTH, (screen_h - 40.0) / HEIGHT)
            if self._scale > max_scale:
                self._scale = max(0.65, max_scale)
        except Exception:
            pass
        self._cw = max(1, int(round(WIDTH * self._scale)))
        self._ch = max(1, int(round(HEIGHT * self._scale)))

        self._items = self._build_items()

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
        self.window.bind("<MouseWheel>", self._on_wheel)
        self.window.bind("<Button-4>", self._on_wheel)
        self.window.bind("<Button-5>", self._on_wheel)
        self.window.bind("<Escape>", lambda _e: self.close())
        self._render()

    # ── Геометрия и служебные ──────────────────────────────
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

    def _font_spec(self, size: float, weight: str = "normal"):
        if weight == "semibold":
            return (FONT_FAMILY_SEMIBOLD, -self._p(size), "normal")
        return (FONT_FAMILY, -self._p(size), weight)

    def width_px(self) -> int:
        return self._cw

    def height_px(self) -> int:
        return self._ch

    @property
    def level(self) -> int:
        return self._level

    def set_status(self, text: str, active: bool = False) -> None:
        self._status = str(text or "")
        self._status_active = bool(active)
        self._safe_render()

    def set_league(self, league: str) -> None:
        self._league = str(league or "")
        self._safe_render()

    def _safe_render(self) -> None:
        if self._closed:
            return
        try:
            if not self.window.winfo_exists():
                return
        except Exception:
            return
        self._render()

    def _build_items(self) -> list[dict]:
        t = self._text
        items: list[dict] = []
        items.append({
            "kind": "section",
            "title": t["skills"],
            "count": len(KALGUURAN_SKILL_GEMS),
            "note": "",
            "h": SECTION_H,
        })
        for index, gem in enumerate(KALGUURAN_SKILL_GEMS):
            items.append({"kind": "gem", "gem": gem, "alt": bool(index % 2), "h": ROW_H})
        items.append({
            "kind": "section",
            "title": t["supports"],
            "count": len(KALGUURAN_SUPPORT_GEMS),
            "note": t["supports_note"],
            "h": SECTION_H,
        })
        for index, gem in enumerate(KALGUURAN_SUPPORT_GEMS):
            items.append({"kind": "gem", "gem": gem, "alt": bool(index % 2), "h": ROW_H})
        return items

    # ── Отрисовка ──────────────────────────────────────────
    def _text_item(self, x, y, text, size, fill, anchor="nw", weight="normal", width=None):
        options = {
            "text": str(text),
            "font": self._font_spec(size, weight),
            "fill": fill,
            "anchor": anchor,
            "tags": ("ui",),
        }
        if width:
            options["width"] = self._p(width)
        return self.canvas.create_text(self._p(x), self._p(y), **options)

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

    def _poly(self, x0, y0, x1, y1, cut, fill="", outline="", width=1.0):
        points = [
            (x0 + cut, y0), (x1 - cut, y0), (x1, y0 + cut), (x1, y1 - cut),
            (x1 - cut, y1), (x0 + cut, y1), (x0, y1 - cut), (x0, y0 + cut),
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

    def _region(self, x0, y0, x1, y1, callback) -> None:
        self._hit_regions.append((x0, y0, x1, y1, callback))

    def _draw_frame(self) -> None:
        W, H = WIDTH, HEIGHT
        self._poly(0.5, 0.5, W - 0.5, H - 0.5, 8, fill=BG_PANEL, outline="#ab8650", width=1.4)
        self._poly(4, 4, W - 4, H - 4, 6, fill="", outline="#54442a", width=1.0)
        # Уголки-акценты, как в остальных окнах приложения.
        for x0, y0, x1, y1 in ((9, 5, 5, 9), (W - 9, 5, W - 5, 9), (9, H - 5, 5, H - 9), (W - 9, H - 5, W - 5, H - 9)):
            self._line(x0, y0, x1, y1, C_GOLD_BRIGHT, 1.6)

    def _draw_header(self) -> None:
        t = self._text
        W = WIDTH
        title_id = self._text_item(16, 26, t["title"], 14.5, NAME_FG, anchor="w", weight="bold")
        bbox = self.canvas.bbox(title_id)
        sub_x = ((bbox[2] / self._scale) + 10.0) if bbox else 190.0
        self._text_item(sub_x, 27, t["sub"], 10.5, "#8d8374", anchor="w")
        # Кнопка закрытия
        cx, cy, r = W - 24, 26, 5.5
        self._line(cx - r, cy - r, cx + r, cy + r, C_GOLD_BRIGHT, 1.5)
        self._line(cx - r, cy + r, cx + r, cy - r, C_GOLD_BRIGHT, 1.5)
        self._region(W - 42, 8, W - 8, 44, self.close)
        self._line(14, TITLE_H, W - 14, TITLE_H, C_SEP, 1.0)

    def _draw_toolbar(self) -> None:
        t = self._text
        W = WIDTH
        x0, x1 = 16, W - 16
        self._text_item(x0, 84, t["level_label"].upper(), 10, C_GOLD, anchor="w", weight="bold")

        sx0, sy0, sy1 = 142, 68, 98
        minus_x1 = sx0 + 28
        value_x1 = minus_x1 + 46
        plus_x1 = value_x1 + 28
        self._poly(sx0, sy0, minus_x1, sy1, 3, fill=C_DARK, outline=C_CARD_LINE, width=1.0)
        self._poly(minus_x1, sy0, value_x1, sy1, 0, fill=C_DARK, outline=C_CARD_LINE, width=1.0)
        self._poly(value_x1, sy0, plus_x1, sy1, 3, fill=C_DARK, outline=C_CARD_LINE, width=1.0)
        self._text_item((sx0 + minus_x1) / 2.0, (sy0 + sy1) / 2.0, "−", 15, C_GOLD_BRIGHT, anchor="center", weight="bold")
        self._text_item((minus_x1 + value_x1) / 2.0, (sy0 + sy1) / 2.0, str(self._level), 13, FG_TEXT, anchor="center", weight="bold")
        self._text_item((value_x1 + plus_x1) / 2.0, (sy0 + sy1) / 2.0, "+", 15, C_GOLD_BRIGHT, anchor="center", weight="bold")
        if self._level > GEM_LEVEL_MIN:
            self._region(sx0, sy0, minus_x1, sy1, lambda: self._change_level(-1))
        if self._level < GEM_LEVEL_MAX:
            self._region(value_x1, sy0, plus_x1, sy1, lambda: self._change_level(1))

        self._text_item(x1, 66, t["level_note_1"], 10.5, "#8d8374", anchor="ne")
        self._text_item(x1, 82, t["level_note_2"], 10.5, "#8d8374", anchor="ne")

    def _draw_section(self, item: dict, y: float) -> None:
        h = item["h"]
        mid = y + h / 2.0
        d = 4.2
        dx, dy = 16.0, mid
        self.canvas.create_polygon(
            self._p(dx), self._p(dy - d), self._p(dx + d), self._p(dy),
            self._p(dx), self._p(dy + d), self._p(dx - d), self._p(dy),
            fill=C_GOLD, outline="", tags=("ui",),
        )
        self._text_item(26, mid, item["title"].upper(), 10, MUTED_FG, anchor="w", weight="semibold")
        count = str(item["count"])
        bx0 = 26 + len(item["title"]) * 6.5 + 12
        self._poly(bx0, mid - 8, bx0 + 24, mid + 8, 2, fill=C_DARK, outline=C_CARD_LINE, width=1.0)
        self._text_item(bx0 + 12, mid, count, 9.5, BODY_FG, anchor="center", weight="semibold")
        if item.get("note"):
            self._text_item(WIDTH - 16, mid, item["note"], 9.5, "#7f786c", anchor="e")

    def _draw_gem_row(self, item: dict, y: float) -> None:
        gem = item["gem"]
        h = item["h"]
        x0, x1 = 10, WIDTH - 10
        if item.get("alt"):
            self._poly(x0, y, x1, y + h - 1, 2, fill="#0f1319")
        self._line(x0 + 4, y + h - 1, x1 - 4, y + h - 1, "#201b13", 1.0)
        name = gem_display_name(gem, self._language)
        self._text_item(24, y + h / 2.0, name, 12.5, BODY_FG, anchor="w")

        bx1 = WIDTH - 16
        bx0 = bx1 - SEARCH_BTN_W
        by0 = y + (h - SEARCH_BTN_H) / 2.0
        by1 = by0 + SEARCH_BTN_H
        self._poly(bx0, by0, bx1, by1, 4, fill=C_DARK, outline=C_GOLD, width=1.1)
        self._text_item((bx0 + bx1) / 2.0, (by0 + by1) / 2.0, self._text["search"], 11, FG_TEXT, anchor="center")
        self._region(bx0, by0, bx1, by1, lambda g=gem: self._launch_search(g))
        self._visible_rows.append((y, y + h, gem))

    def _draw_list(self) -> None:
        list_top = LIST_TOP
        list_bottom = HEIGHT - FOOTER_H
        list_h = list_bottom - list_top
        if not self._items:
            return
        self._top_index = max(0, min(self._top_index, len(self._items) - 1))
        y = float(list_top + 2)
        for index in range(self._top_index, len(self._items)):
            item = self._items[index]
            h = item["h"]
            if y + h > list_bottom + 0.5:
                break
            if item["kind"] == "section":
                self._draw_section(item, y)
            else:
                self._draw_gem_row(item, y)
            y += h

        total_h = sum(item["h"] for item in self._items)
        if total_h > list_h:
            track_x = WIDTH - 8
            track_top, track_bottom = list_top + 4, list_bottom - 4
            track_h = track_bottom - track_top
            thumb_h = max(22.0, track_h * list_h / total_h)
            before = sum(item["h"] for item in self._items[: self._top_index])
            max_scroll = max(1.0, total_h - list_h)
            frac = max(0.0, min(1.0, before / max_scroll))
            thumb_top = track_top + (track_h - thumb_h) * frac
            self._line(track_x, track_top, track_x, track_bottom, "#1c1a15", 3.0)
            self._line(track_x, thumb_top, track_x, thumb_top + thumb_h, "#4a3c24", 3.0)

    def _draw_footer(self) -> None:
        W, H = WIDTH, HEIGHT
        top = H - FOOTER_H
        self._line(14, top, W - 14, top, C_SEP, 1.0)
        mid = top + FOOTER_H / 2.0
        status_color = C_GOLD_BRIGHT if self._status_active else "#8d8374"
        self._text_item(16, mid, self._status, 10.5, status_color, anchor="w")
        if self._league:
            self._text_item(W - 16, mid, self._text["league"].format(league=self._league), 10.5, "#8d8374", anchor="e")

    def _render(self) -> None:
        try:
            if not self.window.winfo_exists():
                return
        except Exception:
            return
        self.canvas.delete("ui")
        self._hit_regions = []
        self._visible_rows = []
        self._draw_frame()
        self._draw_header()
        self._draw_toolbar()
        self._draw_list()
        self._draw_footer()

    # ── Действия ───────────────────────────────────────────
    def _change_level(self, delta: int) -> None:
        new_level = normalize_gem_level(self._level + int(delta))
        if new_level == self._level:
            return
        self._level = new_level
        self._safe_render()

    def _launch_search(self, gem) -> None:
        name = gem_display_name(gem, self._language)
        self._status = self._text["searching"].format(name=name)
        self._status_active = True
        self._safe_render()
        if self._on_search is not None:
            try:
                self._on_search(gem, self._level)
            except Exception:
                pass

    def _scroll(self, delta: int) -> None:
        if not self._items:
            return
        new_top = self._top_index + int(delta)
        new_top = max(0, min(new_top, len(self._items) - 1))
        if new_top == self._top_index:
            return
        self._top_index = new_top
        self._safe_render()

    def _on_wheel(self, event) -> str:
        try:
            if getattr(event, "num", None) == 4:
                delta = -3
            elif getattr(event, "num", None) == 5:
                delta = 3
            else:
                value = int(getattr(event, "delta", 0) or 0)
                delta = -3 if value > 0 else 3
        except Exception:
            delta = 0
        if delta:
            self._scroll(delta)
        return "break"

    def _hit_at(self, lx: float, ly: float):
        for x0, y0, x1, y1, callback in reversed(self._hit_regions):
            if x0 <= lx <= x1 and y0 <= ly <= y1:
                return callback
        return None

    def _on_press(self, event) -> None:
        lx = event.x / self._scale
        ly = event.y / self._scale
        callback = self._hit_at(lx, ly)
        if callback is not None:
            callback()
            return
        if ly < TITLE_H:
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

    def _on_release(self, _event) -> None:
        self._drag = None

    def _on_motion(self, event) -> None:
        lx = event.x / self._scale
        ly = event.y / self._scale
        over = self._hit_at(lx, ly) is not None
        try:
            self.canvas.configure(cursor="hand2" if over else "")
        except Exception:
            pass

    def _on_leave(self, _event) -> None:
        try:
            self.canvas.configure(cursor="")
        except Exception:
            pass

    # ── Показ и закрытие ───────────────────────────────────
    def show_at(self, x: int, y: int) -> None:
        try:
            self.window.geometry(f"{self._cw}x{self._ch}+{int(x)}+{int(y)}")
            self.window.deiconify()
            self.window.lift()
            self.window.focus_force()
        except Exception:
            pass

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
        try:
            self.window.destroy()
        except Exception:
            pass
        if self._on_close is not None:
            try:
                self._on_close()
            except Exception:
                pass
