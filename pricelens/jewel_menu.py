"""Выпадающее окно выбора уникального самоцвета при сканировании базы самоцвета."""

from __future__ import annotations

from pricelens.mod_menu import (
    BG_KEY,
    BG_PANEL,
    BODY_FG,
    C_SEP,
    FG_TEXT,
    FONT_FAMILY,
    MUTED_FG,
    NAME_FG,
)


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


class JewelChoiceWindow:
    """Небольшое окно со списком уникальных самоцветов выбранной базы."""

    WIDTH = 300
    ROW_H = 30
    PAD = 8
    TITLE_H = 34
    POLL_MS = 50

    def __init__(self, parent, title: str, jewels, language: str = "ru", on_select=None, on_close=None) -> None:
        import tkinter as tk

        self._tk = tk
        self._parent = parent
        self._title = str(title or "")
        self._jewels = tuple(jewels or ())
        self._language = "en" if str(language or "").lower().startswith("en") else "ru"
        self._on_select = on_select
        self._on_close = on_close
        self._closed = False
        self._hover: int | None = None
        self._click_was_down = _left_button_pressed()
        self._poll_job = None
        self._scale = self._detect_scale(parent)
        self._cw = max(1, int(round(self.WIDTH * self._scale)))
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
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Leave>", self._on_leave)
        self.canvas.bind("<ButtonPress-1>", self._on_click)
        try:
            self.window.bind("<Escape>", lambda _e: self.close())
        except Exception:
            pass
        self._render()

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
        return (FONT_FAMILY, -self._p(size), weight)

    def _logical_height(self) -> float:
        return self.TITLE_H + self.PAD + len(self._jewels) * self.ROW_H + self.PAD

    def width_px(self) -> int:
        return self._cw

    def height_px(self) -> int:
        return self._ch

    def _poly(self, x0, y0, x1, y1, cut, fill="", outline="", width=1.0):
        points = (
            (x0 + cut, y0), (x1 - cut, y0), (x1, y0 + cut), (x1, y1 - cut),
            (x1 - cut, y1), (x0 + cut, y1), (x0, y1 - cut), (x0, y0 + cut),
        )
        flat = []
        for px, py in points:
            flat.extend((self._p(px), self._p(py)))
        return self.canvas.create_polygon(
            *flat,
            fill=fill,
            outline=outline,
            width=max(1, self._p(width)) if outline else 0,
        )

    def _row_label(self, index: int) -> str:
        jewel = self._jewels[index]
        return jewel.name_en if self._language == "en" else jewel.name_ru

    def _row_span(self, index: int) -> tuple[float, float]:
        top = self.TITLE_H + self.PAD + index * self.ROW_H
        return top, top + self.ROW_H

    def _render(self) -> None:
        try:
            if not self.window.winfo_exists():
                return
        except Exception:
            return
        self.canvas.delete("all")
        width, height = self.WIDTH, self._logical_height()
        self._poly(0.5, 0.5, width - 0.5, height - 0.5, 6, fill=BG_PANEL, outline="#ab8650", width=1.4)
        self._poly(4, 4, width - 4, height - 4, 4, fill="", outline="#54442a", width=1.0)
        self.canvas.create_text(
            self._p(14),
            self._p(self.TITLE_H / 2 + 2),
            text=self._title,
            anchor="w",
            font=self._font_spec(12, "bold"),
            fill=NAME_FG,
        )
        self.canvas.create_line(
            self._p(12), self._p(self.TITLE_H + 2), self._p(width - 12), self._p(self.TITLE_H + 2),
            fill=C_SEP, width=max(1, self._p(1.0)),
        )
        for index in range(len(self._jewels)):
            ry0, ry1 = self._row_span(index)
            hovered = index == self._hover
            if hovered:
                self._poly(
                    self.PAD, ry0 + 1, width - self.PAD, ry1 - 1, 3,
                    fill="#11161d", outline="#6b5735", width=1.0,
                )
            self.canvas.create_text(
                self._p(self.PAD + 10),
                self._p((ry0 + ry1) / 2.0),
                text=self._row_label(index),
                anchor="w",
                font=self._font_spec(11.5, "semibold" if hovered else "normal"),
                fill=FG_TEXT if hovered else BODY_FG,
            )
        if not self._jewels:
            self.canvas.create_text(
                self._p(width / 2.0),
                self._p(self.TITLE_H + self.PAD + self.ROW_H / 2.0),
                text="Нет предметов" if self._language != "en" else "No items",
                font=self._font_spec(11),
                fill=MUTED_FG,
            )

    def _row_index(self, event) -> int | None:
        try:
            ly = event.y / self._scale
        except Exception:
            return None
        index = int((ly - self.TITLE_H - self.PAD) // self.ROW_H)
        return index if 0 <= index < len(self._jewels) else None

    def _on_motion(self, event) -> None:
        index = self._row_index(event)
        if index != self._hover:
            self._hover = index
            self._render()

    def _on_leave(self, _event) -> None:
        if self._hover is not None:
            self._hover = None
            self._render()

    def _on_click(self, event) -> None:
        index = self._row_index(event)
        if index is None:
            return
        jewel = self._jewels[index]
        self.close()
        if self._on_select is not None:
            try:
                self._on_select(jewel)
            except Exception:
                pass

    def show_at(self, x: int, y: int) -> None:
        try:
            self.window.geometry(f"{self._cw}x{self._ch}+{int(x)}+{int(y)}")
            self.window.deiconify()
            self.window.lift()
        except Exception:
            pass
        self._schedule_poll()

    def _schedule_poll(self) -> None:
        if self._closed:
            return
        try:
            self._poll_job = self.window.after(self.POLL_MS, self._poll)
        except Exception:
            self._poll_job = None

    def _poll(self) -> None:
        self._poll_job = None
        if self._closed:
            return
        try:
            if not self.window.winfo_exists():
                self.close()
                return
        except Exception:
            self.close()
            return
        pressed = _left_button_pressed()
        was_down = self._click_was_down
        self._click_was_down = pressed
        if pressed and not was_down:
            pos = _cursor_screen_pos()
            if pos is not None and not self.contains_screen_point(pos[0], pos[1]):
                self.close()
                return
        self._schedule_poll()

    def contains_screen_point(self, x: int, y: int) -> bool:
        try:
            wx = self.window.winfo_rootx()
            wy = self.window.winfo_rooty()
            ww = self.window.winfo_width()
            wh = self.window.winfo_height()
            return wx <= x < wx + ww and wy <= y < wy + wh
        except Exception:
            return False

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
        job = self._poll_job
        self._poll_job = None
        if job is not None:
            try:
                self.window.after_cancel(job)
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
