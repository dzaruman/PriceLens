from PIL import Image

from pricelens.tray import Tray, _load_image, about_text, tooltip_text


class FakeIcon:
    def __init__(self, title=""):
        self.stopped = 0
        self.title = title
        self.menu_updates = 0

    def stop(self):
        self.stopped += 1

    def update_menu(self):
        self.menu_updates += 1


def test_load_image_falls_back_when_icon_missing(tmp_path):
    img = _load_image(tmp_path / "missing.png")
    assert isinstance(img, Image.Image)
    assert img.size == (64, 64)


def test_quit_calls_callback_and_stops_icon(tmp_path):
    calls = []
    tray = Tray(tmp_path / "missing.png", lambda: calls.append(1))
    fake = FakeIcon()
    tray._icon = fake
    tray._quit()
    assert calls == [1]
    assert fake.stopped == 1
    assert tray._icon is None


def test_quit_still_stops_icon_when_callback_raises(tmp_path):
    tray = Tray(tmp_path / "missing.png", lambda: (_ for _ in ()).throw(RuntimeError("x")))
    fake = FakeIcon()
    tray._icon = fake
    try:
        tray._quit()
    except RuntimeError:
        pass
    assert fake.stopped == 1
    assert tray._icon is None


def test_tooltip_text_shows_available_update():
    assert tooltip_text("0.1.20") == "PriceLens v0.1.20"
    assert tooltip_text("0.1.20", "0.2.0") == "PriceLens v0.1.20 — доступно обновление v0.2.0"


def test_set_update_state_updates_icon_title_and_menu(tmp_path):
    from pricelens.version import display_version

    tray = Tray(tmp_path / "missing.png", lambda: None, on_check_updates=lambda: None, on_apply_update=lambda: None)
    fake = FakeIcon()
    tray._icon = fake
    tray.set_update_state("0.2.0", "Скачивание обновления v0.2.0…", busy=True)
    assert fake.title == tooltip_text(display_version(), "0.2.0")
    assert "доступно обновление v0.2.0" in fake.title
    assert fake.menu_updates == 1
    assert tray._apply_text() == "Обновление…"
    tray.set_update_state("0.2.0", "", busy=False)
    assert tray._apply_text() == "Обновить до v0.2.0 и перезапустить"
    tray.set_update_state(None, "", busy=False)
    assert fake.title == tooltip_text(display_version())
    assert "доступно" not in fake.title


def test_menu_has_update_and_check_actions(tmp_path):
    import pystray

    calls = []
    tray = Tray(
        tmp_path / "missing.png",
        lambda: calls.append("quit"),
        on_check_updates=lambda: calls.append("check"),
        on_apply_update=lambda: calls.append("apply"),
        on_about=lambda: calls.append("about"),
        on_refresh_prices=lambda: calls.append("prices"),
    )
    tray.set_update_state("0.2.0", "", busy=False)
    items = [item for item in tray._make_menu().items if item is not pystray.Menu.SEPARATOR]
    texts = [item.text for item in items]
    assert texts[0] == "Обновить до v0.2.0 и перезапустить"
    assert items[0].visible and items[0].enabled
    assert "Проверить обновления" in texts
    assert "Обновить цены сейчас" in texts
    assert "О программе" in texts
    assert texts[-1] == "Выход"
    tray._apply()
    tray._check()
    tray._about()
    tray._refresh_prices()
    assert calls == ["apply", "check", "about", "prices"]

    tray.set_update_state("0.2.0", "", busy=True)
    items = [item for item in tray._make_menu().items if item is not pystray.Menu.SEPARATOR]
    assert items[0].text == "Обновление…"
    assert not items[0].enabled
    assert not items[1].enabled


def test_about_text_contains_version_and_repo():
    text = about_text("0.1.22")
    assert "PriceLens v0.1.22" in text
    assert "https://github.com/dzaruman/PriceLens" in text
    assert "isn't affiliated with or endorsed by Grinding Gear Games" in text


def test_menu_has_settings_item(tmp_path):
    calls = []
    tray = Tray(
        tmp_path / "missing.png",
        lambda: None,
        on_open_settings=lambda: calls.append("settings"),
    )
    items = [item for item in tray._make_menu().items if item.text]
    settings = [item for item in items if item.text == "Настройки…"]
    assert len(settings) == 1
    settings[0](None)
    assert calls == ["settings"]


def test_settings_item_hidden_without_callback(tmp_path):
    tray = Tray(tmp_path / "missing.png", lambda: None)
    texts = [item.text for item in tray._make_menu().items if item.text]
    assert "Настройки…" not in texts
