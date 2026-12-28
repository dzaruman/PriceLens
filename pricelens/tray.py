import threading
from pathlib import Path

from pricelens.version import display_version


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


class Tray:
    def __init__(
        self,
        icon_path,
        on_quit,
        on_check_updates=None,
        on_apply_update=None,
        on_refresh_prices=None,
        on_open_settings=None,
        on_open_kalguuran=None,
        is_updates_enabled=None,
    ) -> None:
        self._icon_path = Path(icon_path)
        self._on_quit = on_quit
        self._on_check_updates = on_check_updates
        self._on_apply_update = on_apply_update
        self._on_refresh_prices = on_refresh_prices
        self._on_open_settings = on_open_settings
        self._on_open_kalguuran = on_open_kalguuran
        self._is_updates_enabled = is_updates_enabled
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

    def _updates_enabled(self) -> bool:
        if self._is_updates_enabled is None:
            return True
        try:
            return bool(self._is_updates_enabled())
        except Exception:
            return True

    def _update_action(self, icon=None, item=None) -> None:
        if self._busy:
            return
        if self._update_version:
            self._apply()
        else:
            self._check()

    def _refresh_prices(self, icon=None, item=None) -> None:
        if self._on_refresh_prices is not None:
            self._on_refresh_prices()

    def _open_settings(self, icon=None, item=None) -> None:
        if self._on_open_settings is not None:
            self._on_open_settings()

    def _open_kalguuran(self, icon=None, item=None) -> None:
        if self._on_open_kalguuran is not None:
            self._on_open_kalguuran()

    def _update_text(self, item=None) -> str:
        if self._busy:
            return "Обновление…" if self._update_version else "Проверка обновлений…"
        if self._update_version:
            return "Обновить"
        return "Проверить обновления"

    def _make_menu(self):
        import pystray

        items = []
        if self._on_check_updates is not None or self._on_apply_update is not None:
            items.append(
                pystray.MenuItem(
                    self._update_text,
                    self._update_action,
                    enabled=lambda item: not self._busy,
                    visible=lambda item: self._updates_enabled() and self._has_update_action(),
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
                    visible=lambda item: bool(self._status_text) and self._updates_enabled(),
                )
            )
        if self._on_open_kalguuran is not None:
            items.append(pystray.MenuItem("Калгуурские камни", self._open_kalguuran))
        if self._on_open_settings is not None:
            items.append(pystray.MenuItem("Настройки…", self._open_settings, default=True))
        if items:
            items.append(pystray.Menu.SEPARATOR)
        items.append(pystray.MenuItem("Выход", self._quit))
        return pystray.Menu(*items)

    def _has_update_action(self) -> bool:
        if self._update_version:
            return self._on_apply_update is not None
        return self._on_check_updates is not None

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
