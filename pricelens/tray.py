import threading
from pathlib import Path

from pricelens.version import __version__, display_version

GGG_DISCLAIMER = (
    "This product isn't affiliated with or endorsed by Grinding Gear Games in any way."
)


def _load_image(icon_path):
    from PIL import Image, ImageDraw

    try:
        with Image.open(Path(icon_path)) as img:
            return img.convert("RGBA")
    except Exception:
        image = Image.new("RGBA", (64, 64), (18, 20, 28, 255))
        draw = ImageDraw.Draw(image)
        draw.ellipse((10, 10, 54, 54), fill=(232, 216, 168, 255))
        return image


def tooltip_text(version: str, update_version: str | None = None) -> str:
    base = f"PriceLens v{version}"
    if update_version:
        return f"{base} — доступно обновление v{update_version}"
    return base


def about_text(version: str | None = None) -> str:
    version = version or display_version()
    return (
        f"PriceLens v{version}\n\n"
        "Подсказка цен для Path of Exile 2.\n"
        "Цены и курсы: poe.ninja.\n\n"
        f"{GGG_DISCLAIMER}\n\n"
        "https://github.com/dzaruman/PriceLens"
    )


def show_about(version: str | None = None) -> None:
    try:
        import ctypes

        version = version or display_version()
        MB_ICONINFORMATION = 0x40
        MB_TOPMOST = 0x40000
        ctypes.windll.user32.MessageBoxW(
            0,
            about_text(version),
            f"О программе PriceLens v{version}",
            MB_ICONINFORMATION | MB_TOPMOST,
        )
    except Exception:
        pass


class Tray:
    def __init__(
        self,
        icon_path,
        on_quit,
        on_check_updates=None,
        on_apply_update=None,
        on_about=None,
        on_refresh_prices=None,
        on_open_settings=None,
    ) -> None:
        self._icon_path = Path(icon_path)
        self._on_quit = on_quit
        self._on_check_updates = on_check_updates
        self._on_apply_update = on_apply_update
        self._on_about = on_about
        self._on_refresh_prices = on_refresh_prices
        self._on_open_settings = on_open_settings
        self._icon = None
        self._thread = None
        self._update_version: str | None = None
        self._status_text = ""
        self._busy = False

    def _quit(self, icon=None, item=None) -> None:
        try:
            if self._on_quit is not None:
                self._on_quit()
        finally:
            self.stop()

    def _check(self, icon=None, item=None) -> None:
        if self._on_check_updates is not None:
            self._on_check_updates()

    def _apply(self, icon=None, item=None) -> None:
        if self._on_apply_update is not None:
            self._on_apply_update()

    def _about(self, icon=None, item=None) -> None:
        if self._on_about is not None:
            self._on_about()
        else:
            threading.Thread(target=show_about, daemon=True).start()

    def _refresh_prices(self, icon=None, item=None) -> None:
        if self._on_refresh_prices is not None:
            self._on_refresh_prices()

    def _open_settings(self, icon=None, item=None) -> None:
        if self._on_open_settings is not None:
            self._on_open_settings()

    def _apply_text(self, item=None) -> str:
        if self._busy:
            return "Обновление…"
        if self._update_version:
            return f"Обновить до v{self._update_version} и перезапустить"
        return "Обновить и перезапустить"

    def _check_text(self, item=None) -> str:
        return "Проверка обновлений…" if self._busy else "Проверить обновления"

    def _make_menu(self):
        import pystray

        items = []
        if self._on_apply_update is not None:
            items.append(
                pystray.MenuItem(
                    self._apply_text,
                    self._apply,
                    visible=lambda item: bool(self._update_version),
                    enabled=lambda item: not self._busy,
                )
            )
        if self._on_check_updates is not None:
            items.append(
                pystray.MenuItem(
                    self._check_text,
                    self._check,
                    enabled=lambda item: not self._busy,
                )
            )
        if self._on_refresh_prices is not None:
            items.append(pystray.MenuItem("Обновить цены сейчас", self._refresh_prices))
        if self._on_check_updates is not None or self._on_apply_update is not None:
            items.append(
                pystray.MenuItem(
                    lambda item: self._status_text,
                    None,
                    enabled=False,
                    visible=lambda item: bool(self._status_text),
                )
            )
        if self._on_open_settings is not None:
            items.append(pystray.MenuItem("Настройки…", self._open_settings))
        if items:
            items.append(pystray.Menu.SEPARATOR)
        items.append(pystray.MenuItem("О программе", self._about))
        items.append(pystray.MenuItem("Выход", self._quit))
        return pystray.Menu(*items)

    def _refresh_icon(self) -> None:
        icon = self._icon
        if icon is None:
            return
        try:
            icon.title = tooltip_text(display_version(), self._update_version)
        except Exception:
            pass
        try:
            icon.update_menu()
        except Exception:
            pass

    def refresh_menu(self) -> None:
        self._refresh_icon()

    def notify(self, title: str, message: str) -> None:
        icon = self._icon
        if icon is None:
            return
        try:
            icon.notify(str(message), str(title))
        except Exception:
            pass

    def set_update_state(
        self,
        version: str | None = None,
        status_text: str = "",
        busy: bool = False,
    ) -> None:
        self._update_version = version
        self._status_text = status_text
        self._busy = busy
        self._refresh_icon()

    def start(self) -> bool:
        try:
            import pystray

            image = _load_image(self._icon_path)
            menu = self._make_menu()
            title = tooltip_text(display_version(), self._update_version)
            self._icon = pystray.Icon("pricelens", image, title, menu)
            self._thread = threading.Thread(target=self._icon.run, daemon=True)
            self._thread.start()
            return True
        except Exception:
            self._icon = None
            return False

    def stop(self) -> None:
        icon = self._icon
        if icon is None:
            return
        self._icon = None
        try:
            icon.stop()
        except Exception:
            pass
