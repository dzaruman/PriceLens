import json

from pricelens import trade_client as tc
from pricelens.mod_pricing import summarize_listings


class FakeResponse:
    def __init__(self, status_code, payload=None, headers=None):
        self.status_code = status_code
        self._payload = payload
        self.headers = headers or {}

    def json(self):
        return self._payload


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def _next(self, method, url, kwargs):
        self.calls.append({"method": method, "url": url, **kwargs})
        return self.responses.pop(0)

    def post(self, url, **kwargs):
        return self._next("POST", url, kwargs)

    def get(self, url, **kwargs):
        return self._next("GET", url, kwargs)


def test_fetch_uses_localized_host_and_falls_back_to_www():
    session = FakeSession([
        FakeResponse(500, {}),
        FakeResponse(200, {"result": [{"id": "1"}]}),
    ])
    client = tc.TradeClient(session=session, league="Standard", fetch_host="ru.pathofexile.com")
    rows = client.fetch(["1"], "qid")
    assert rows == [{"id": "1"}]
    assert session.calls[0]["url"] == "https://ru.pathofexile.com/api/trade2/fetch/1"
    assert session.calls[1]["url"] == "https://www.pathofexile.com/api/trade2/fetch/1"


def test_trade_client_has_no_authorized_cookie_helpers():
    assert not hasattr(tc.TradeClient, "fetch_listing")
    assert not hasattr(tc.TradeClient, "whisper")


def test_stale_poesessid_removed_from_loaded_config(tmp_path):
    from pricelens.config import load_config

    path = tmp_path / "config.json"
    path.write_text(json.dumps({"league": "Standard", "trade_poesessid": "secret"}), encoding="utf-8")
    cfg = load_config(path)
    assert cfg["league"] == "Standard"
    assert "trade_poesessid" not in cfg


def test_summarize_listings_marks_instant_and_listing_id():
    rows = summarize_listings(
        [
            {
                "id": "listing-1",
                "listing": {
                    "fee": 123,
                    "price": {"amount": 1, "currency": "chaos"},
                    "account": {"name": "Seller"},
                },
                "item": {"name": "Иномерный мандат", "typeLine": "Плитка Экспедиции", "rarity": "rare"},
            }
        ],
        language="ru",
    )
    assert rows[0]["listing_id"] == "listing-1"
    assert rows[0]["instant"] is True
    assert rows[0]["preview"]["name"] == "Иномерный мандат"
    assert rows[0]["preview"]["base"] == "Плитка Экспедиции"


def test_preview_splits_multiline_mods_into_separate_lines():
    from pricelens.mod_pricing import _preview_data
    from pricelens import mod_menu

    preview = _preview_data(
        {
            "name": "Тест",
            "typeLine": "Плитка Заражения",
            "rarity": "rare",
            "implicitMods": ["Добавляет Заражение на карту\nОсталось зарядов - 10"],
        },
        "1", "", "Seller", language="ru",
    )
    assert [mod["text"] for mod in preview["mods"]] == [
        "Добавляет Заражение на карту",
        "Осталось зарядов - 10",
    ]
    assert all("\n" not in mod["text"] for mod in preview["mods"])

    popup = object.__new__(mod_menu.ListingPreview)
    popup._data = {"rarity": "rare", "mods": [{"text": "Строка 1\nСтрока 2", "type": "implicit"}]}
    popup._language = "ru"
    lines = popup._build_lines()
    assert [text for text, _color in lines] == ["Строка 1", "Строка 2"]


def test_preview_sockets_mark_filled_and_empty():
    from pricelens.mod_pricing import _preview_data

    empty = _preview_data(
        {
            "typeLine": "Лук подвижника",
            "rarity": "normal",
            "sockets": [{"group": 0, "type": "rune"}, {"group": 1, "type": "rune"}, {"group": 2, "type": "rune"}],
        },
        "1", "", "Seller", language="ru",
    )
    assert [sock["filled"] for sock in empty["sockets"]] == [False, False, False]

    filled = _preview_data(
        {
            "typeLine": "Тяжёлый лук",
            "rarity": "rare",
            "sockets": [{"group": 0, "type": "rune"}, {"group": 1, "type": "rune"}, {"group": 2, "type": "rune"}],
            "socketedItems": [{"socket": 0, "typeLine": "Руна"}, {"socket": 2, "typeLine": "Руна"}],
        },
        "1", "", "Seller", language="ru",
    )
    assert [sock["filled"] for sock in filled["sockets"]] == [True, False, True]


def test_preview_ignores_linked_label_line():
    from pricelens.mod_pricing import _preview_data

    preview = _preview_data(
        {
            "typeLine": "Лук",
            "rarity": "rare",
            "runeMods": [
                {"description": "[ShamanOnlyMods|Связаны]:"},
                {"description": "[ShamanOnlyMods|Связаны]: +2 к лимиту умений расселин"},
                {"description": "+20 к максимуму здоровья"},
            ],
        },
        "1", "", "Seller", language="ru",
    )
    assert [mod["text"] for mod in preview["mods"]] == ["+20 к максимуму здоровья"]


def test_parse_item_text_ignores_linked_label_line():
    from pricelens.item_text import parse_item_text

    item = parse_item_text(
        "Класс предмета: Перчатки\n"
        "Редкость: Редкий\n"
        "Тест\n"
        "Испорченные лапы\n"
        "--------\n"
        "Связаны: +2 к лимиту умений расселин\n"
        "+48 к уклонению\n"
    )
    assert item is not None
    assert [mod.text for mod in item.mods] == ["+48 к уклонению"]


def test_wheel_adjust_variable_steps_and_clamps():
    from types import SimpleNamespace
    from pricelens import mod_menu

    class Var:
        def __init__(self, value):
            self.value = str(value)

        def get(self):
            return self.value

        def set(self, value):
            self.value = str(value)

    var = Var("70")
    assert mod_menu.ModMenuWindow._wheel_adjust_variable(None, var, SimpleNamespace(delta=120)) == "break"
    assert var.get() == "71"
    mod_menu.ModMenuWindow._wheel_adjust_variable(None, var, SimpleNamespace(delta=-120))
    assert var.get() == "70"
    mod_menu.ModMenuWindow._wheel_adjust_variable(None, var, SimpleNamespace(delta=-120))
    mod_menu.ModMenuWindow._wheel_adjust_variable(None, var, SimpleNamespace(delta=-120))
    assert var.get() == "68"
    zero = Var("0")
    mod_menu.ModMenuWindow._wheel_adjust_variable(None, zero, SimpleNamespace(delta=-120))
    assert zero.get() == "0"
    decimal = Var("145.3")
    mod_menu.ModMenuWindow._wheel_adjust_variable(None, decimal, SimpleNamespace(delta=120))
    assert decimal.get() == "145.4"


def test_listing_preview_marks_rune_mods_with_filled_circle():
    from pricelens import mod_menu

    popup = object.__new__(mod_menu.ListingPreview)
    popup._data = {
        "rarity": "rare",
        "mods": [
            {"text": "+20 к максимуму здоровья", "type": "rune"},
            {"text": "+10 к силе", "type": "explicit"},
        ],
    }
    popup._language = "ru"
    lines = popup._build_lines()
    assert [text for text, _color in lines] == [
        "● +20 к максимуму здоровья",
        "+10 к силе",
    ]
