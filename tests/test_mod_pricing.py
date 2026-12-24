from pricelens.mod_pricing import ModPriceChecker
from pricelens.mod_stats import BaseTypes, ModStats

RARE_RU = """Класс предмета: Кольца
Редкость: Редкий
Гибельный вихрь
Золотое кольцо
--------
Уровень предмета: 84
--------
{ Префикс "Живучий" (Уровень: 3) — Здоровье }
+70 к максимуму здоровья
{ Суффикс "огня" (Уровень: 2) — Стихия, Огонь, Сопротивление }
+30% к сопротивлению огню
"""

MOD_STATS = ModStats(
    {
        "stats": [
            {
                "id": "base_maximum_life",
                "better": 1,
                "matchers": {"ru": ["# к максимуму здоровья"]},
                "ids": {"explicit": "explicit.stat_3299347043"},
            },
            {
                "id": "base_fire_damage_resistance_%",
                "better": 1,
                "matchers": {"ru": ["#% к сопротивлению огню"]},
                "ids": {"explicit": "explicit.stat_3372524247"},
            },
        ]
    }
)
BASE_TYPES = BaseTypes({"bases": {"ru": {"Золотое кольцо": "Gold Ring"}}})


class FakeClient:
    def __init__(self, search_responses, listings=None):
        self.search_responses = list(search_responses)
        self.listings = listings or []
        self.searches = []
        self.fetches = []
        self.league = ""
        self.last_error = ""

    def search(self, query):
        self.searches.append(query)
        if not self.search_responses:
            return None
        return self.search_responses.pop(0)

    def fetch(self, ids, query_id):
        self.fetches.append((list(ids), query_id))
        return self.listings


LISTINGS = [
    {"listing": {"price": {"amount": 40, "currency": "chaos"}}},
    {"listing": {"price": {"amount": 50, "currency": "chaos"}}},
    {"listing": {"price": {"amount": 60, "currency": "chaos"}}},
]


def test_check_uses_relaxed_plan_when_strict_plan_has_no_listings():
    client = FakeClient(
        [
            {"id": "q1", "total": 0, "result": []},
            {"id": "q2", "total": 7, "result": ["a", "b"]},
        ],
        listings=LISTINGS,
    )
    checker = ModPriceChecker(mod_stats=MOD_STATS, base_types=BASE_TYPES, client=client)
    result = checker.check(RARE_RU, language="ru", league="Standard", chaos_per_div=20, exalted_per_div=300)
    assert result.error == ""
    assert result.plan == "mods_presence"
    assert result.total == 7
    assert result.matched_mods == 2
    assert result.total_mods == 2
    assert abs(result.price_div - 2.5) < 1e-9
    assert result.min_div == 2.0
    assert result.search_url.endswith("/Standard/q2")
    assert len(client.searches) == 2
    assert client.fetches == [(["a", "b"], "q2")]


def test_check_emits_progress_before_and_during_fetch():
    class ProgressClient(FakeClient):
        def fetch(self, ids, query_id, concurrent=False, on_chunk=None):
            self.fetches.append((list(ids), query_id))
            if on_chunk is not None:
                on_chunk(0, self.listings[:1], 2)
                on_chunk(1, self.listings[1:], 2)
            return self.listings

    client = ProgressClient(
        [{"id": "q1", "total": 7, "result": ["a", "b", "c"]}],
        listings=LISTINGS,
    )
    progress = []
    checker = ModPriceChecker(mod_stats=MOD_STATS, base_types=BASE_TYPES, client=client)
    result = checker.check(
        RARE_RU,
        language="ru",
        league="Standard",
        chaos_per_div=20,
        exalted_per_div=300,
        on_progress=progress.append,
    )
    assert result.partial is False
    assert progress
    assert all(item.partial for item in progress)
    assert progress[0].total == 7 and progress[0].listings == []
    assert any(item.listings for item in progress)
    assert progress[0].search_url.startswith("https://ru.pathofexile.com/trade2/search/poe2/Standard/")
    assert result.search_url == progress[0].search_url


def test_check_fetches_at_most_twenty_ids():
    client = FakeClient(
        [{"id": "q1", "total": 30, "result": [str(i) for i in range(30)]}],
        listings=LISTINGS,
    )
    checker = ModPriceChecker(mod_stats=MOD_STATS, base_types=BASE_TYPES, client=client)
    checker.check(RARE_RU, language="ru", league="Standard", chaos_per_div=20, exalted_per_div=300)
    assert len(client.fetches[0][0]) == 20


def test_check_caches_result_for_same_item_text():
    client = FakeClient(
        [
            {"id": "q1", "total": 4, "result": ["a"]},
            {"id": "q1", "total": 4, "result": ["a"]},
        ],
        listings=LISTINGS,
    )
    now = {"t": 1000.0}
    checker = ModPriceChecker(
        config={"trade_cache_minutes": 10},
        mod_stats=MOD_STATS,
        base_types=BASE_TYPES,
        client=client,
        clock=lambda: now["t"],
    )
    first = checker.check(RARE_RU, league="Standard", chaos_per_div=20, exalted_per_div=300)
    second = checker.check(RARE_RU, league="Standard", chaos_per_div=20, exalted_per_div=300)
    assert first.cached is False
    assert second.cached is True
    assert second.price_div == first.price_div
    assert len(client.searches) == 1
    now["t"] += 601
    checker.check(RARE_RU, league="Standard", chaos_per_div=20, exalted_per_div=300)
    assert len(client.searches) == 2


def test_check_returns_error_for_non_item_text():
    checker = ModPriceChecker(mod_stats=MOD_STATS, base_types=BASE_TYPES, client=FakeClient([]))
    result = checker.check("просто текст", league="Standard")
    assert result.error == "not_item"
    assert result.price_div is None


def test_check_reports_unresolved_item_without_network():
    client = FakeClient([])
    checker = ModPriceChecker(mod_stats=MOD_STATS, base_types=BASE_TYPES, client=client)
    text = RARE_RU.replace("Золотое кольцо", "Неизвестное кольцо")
    result = checker.check(text, league="Standard")
    assert result.error == "unresolved_item"
    assert client.searches == []


def test_check_returns_total_without_price_when_fetch_gives_no_prices():
    client = FakeClient(
        [
            {"id": "q1", "total": 2, "result": ["a"]},
            {"id": "q2", "total": 2, "result": ["a"]},
            {"id": "q3", "total": 2, "result": ["a"]},
        ],
        listings=[{"listing": {"price": {"amount": 1, "currency": "mirror"}}}],
    )
    checker = ModPriceChecker(mod_stats=MOD_STATS, base_types=BASE_TYPES, client=client)
    result = checker.check(RARE_RU, league="Standard", chaos_per_div=20, exalted_per_div=300)
    assert result.price_div is None
    assert result.total == 2
    assert result.plan == "all_mods"
    assert len(result.listings) == 1
    assert len(client.searches) == 1


def test_check_never_falls_back_to_modless_query_when_mods_selected():
    client = FakeClient(
        [
            {"id": "q1", "total": 0, "result": []},
            {"id": "q2", "total": 0, "result": []},
            {"id": "q3", "total": 0, "result": []},
            {"id": "q4", "total": 99, "result": ["z"]},
        ],
        listings=LISTINGS,
    )
    checker = ModPriceChecker(mod_stats=MOD_STATS, base_types=BASE_TYPES, client=client)
    result = checker.check(
        RARE_RU,
        league="Standard",
        chaos_per_div=20,
        exalted_per_div=300,
        selected_filters=[
            {"stat_id": "explicit.stat_3299347043", "min": 70.0, "max": None},
        ],
        meta={"level": 80, "rarity": "rare", "corrupted": False},
    )
    assert result.total == 0
    assert result.price_div is None
    assert len(client.searches) == 3
    for query in client.searches:
        assert query["type"] == "Gold Ring"
        stat_ids = [entry["id"] for entry in query["stats"][0]["filters"]]
        assert stat_ids == ["explicit.stat_3299347043"]


def test_check_for_tablet_searches_selected_base_and_remaining_uses():
    tablet = (
        "Класс предмета: Плитки\n"
        "Редкость: Редкий\n"
        "Фантастический эдикт\n"
        "Плитка Экспедиции\n"
        "--------\n"
        "Уровень предмета: 82\n"
        "--------\n"
        "Добавляет калгууранскую экспедицию на карту\n"
        "Осталось зарядов - 10\n"
        "--------\n"
    )
    base_types = BaseTypes({"bases": {"ru": {"Плитка Экспедиции": "Expedition Tablet"}}})
    client = FakeClient(
        [{"id": "q1", "total": 5, "result": ["a", "b"]}],
        listings=LISTINGS,
    )
    checker = ModPriceChecker(mod_stats=MOD_STATS, base_types=base_types, client=client)
    result = checker.check(
        tablet,
        language="ru",
        league="Standard",
        chaos_per_div=20,
        exalted_per_div=300,
        selected_filters=[],
        meta={"level": None, "rarity": "rare", "corrupted": False, "base": False},
    )
    assert result.error == ""
    assert result.plan == "base"
    assert result.total == 5
    assert len(client.searches) == 1
    first = client.searches[0]
    assert first["type"] == "Expedition Tablet"
    assert first["stats"][-1]["filters"][0] == {
        "id": "pseudo.pseudo_number_of_uses_remaining",
        "disabled": False,
        "value": {"min": 10, "max": 10},
    }


def test_check_for_tablet_keeps_remaining_uses_filter_without_listings():
    tablet = (
        "Класс предмета: Плитки\n"
        "Редкость: Редкий\n"
        "Фантастический эдикт\n"
        "Плитка Экспедиции\n"
        "--------\n"
        "Уровень предмета: 82\n"
        "--------\n"
        "Добавляет калгууранскую экспедицию на карту\n"
        "Осталось зарядов - 10\n"
        "--------\n"
    )
    base_types = BaseTypes({"bases": {"ru": {"Плитка Экспедиции": "Expedition Tablet"}}})
    client = FakeClient(
        [
            {"id": "q1", "total": 0, "result": []},
            {"id": "q2", "total": 99, "result": ["z"]},
        ],
        listings=LISTINGS,
    )
    checker = ModPriceChecker(mod_stats=MOD_STATS, base_types=base_types, client=client)
    result = checker.check(
        tablet,
        language="ru",
        league="Standard",
        chaos_per_div=20,
        exalted_per_div=300,
        selected_filters=[],
    )
    assert result.total == 0
    assert len(client.searches) == 1
    query = client.searches[0]
    assert query["type"] == "Expedition Tablet"
    assert query["stats"][-1]["filters"][0]["id"] == "pseudo.pseudo_number_of_uses_remaining"


def test_preview_stats_shows_tablet_uses_remaining():
    from pricelens.mod_pricing import _preview_data

    preview = _preview_data(
        {
            "typeLine": "Expedition Tablet",
            "rarity": "rare",
            "implicitMods": [
                {
                    "description": "Добавляет калгууранскую экспедицию на карту\nОсталось зарядов - 10",
                }
            ],
        },
        "1 div",
        "",
        "seller",
        language="ru",
        mod_stats=MOD_STATS,
    )
    assert {"key": "uses", "label": "Заряды", "value": "10"} in preview["stats"]

    preview_en = _preview_data(
        {
            "typeLine": "Expedition Tablet",
            "rarity": "rare",
            "implicitMods": ["Adds a Kalguuran Expedition to a Map \n7 uses remaining"],
        },
        "1 div",
        "",
        "seller",
        language="en",
        mod_stats=MOD_STATS,
    )
    assert {"key": "uses", "label": "Uses remaining", "value": "7"} in preview_en["stats"]
