from pathlib import Path

from pricelens.dictionary import Dictionary
from pricelens.item_text import parse_item_text
from pricelens.mod_pricing import ModPriceChecker
from pricelens.mod_stats import BaseTypes, ModStats
from pricelens.trade_query import build_query_plans

CACHE = Path(__file__).resolve().parent.parent / "cache"

GEM_SKILL_RU = """Класс предмета: Камни умений
Редкость: Камень
Веризиевые проявления
--------
Уровень: 20
--------
Полож. эффект, Приспешник, Постоянное, Длится
--------
Пока умение активно, нанесение удара атакой будет тратить рунический барьер для призыва Веризиевого проявления.
"""

GEM_SUPPORT_RU = """Класс предмета: Камни поддержки
Редкость: Камень
Очищающее пламя
--------
Поддержка, Огонь
--------
Усиливает любое умение, наносящее удары.
"""

MOD_STATS = ModStats({"stats": []})
LISTINGS = [
    {"listing": {"price": {"amount": 40, "currency": "exalted"}}},
    {"listing": {"price": {"amount": 50, "currency": "exalted"}}},
    {"listing": {"price": {"amount": 60, "currency": "exalted"}}},
]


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


def test_kalguuran_gem_lists_include_all_skill_and_support_gems():
    from pricelens.kalguuran_gems import KALGUURAN_SKILL_GEMS, KALGUURAN_SUPPORT_GEMS

    assert len(KALGUURAN_SKILL_GEMS) == 23
    assert len(KALGUURAN_SUPPORT_GEMS) == 7
    assert all(gem.category in ("gem.activegem", "gem.metagem") and gem.level == 20 for gem in KALGUURAN_SKILL_GEMS)
    assert {gem.name_en: gem.category for gem in KALGUURAN_SKILL_GEMS}["Animus Splinters"] == "gem.metagem"
    assert all(gem.category == "gem.supportgem" and gem.level is None for gem in KALGUURAN_SUPPORT_GEMS)


def test_find_kalguuran_gem_by_russian_and_english_names():
    from pricelens.kalguuran_gems import find_gem

    assert find_gem("Веризиевые проявления").name_en == "Verisium Manifestations"
    assert find_gem("Verisium Manifestations").name_ru == "Веризиевые проявления"
    assert find_gem("Очищающее пламя").name_en == "Scouring Flame"
    assert find_gem("Рунокованные клинки").name_en == "Runeforged Blades"
    assert find_gem("Руннокованые клинки").name_en == "Runeforged Blades"
    assert find_gem("Сфера алхимии") is None


def test_cache_dictionary_and_base_types_know_all_kalguuran_gems():
    from pricelens.kalguuran_gems import KALGUURAN_SKILL_GEMS, KALGUURAN_SUPPORT_GEMS, gem_by_item_id

    dictionary = Dictionary.from_cache_dir(CACHE)
    base_types = BaseTypes.from_file(CACHE / "base_types.json")
    for gem in KALGUURAN_SKILL_GEMS + KALGUURAN_SUPPORT_GEMS:
        matches = dictionary.lookup(gem.name_ru, 0.88)
        assert matches and matches[0][0] == gem.item_id, (gem.name_ru, matches[:2])
        assert base_types.base(gem.name_ru, "ru") == gem.name_en, gem.name_ru
        assert gem_by_item_id(gem.item_id) == gem


def test_match_clipboard_item_finds_kalguuran_gems():
    from pricelens.app import match_clipboard_item

    dictionary = Dictionary.from_cache_dir(CACHE)
    assert match_clipboard_item(GEM_SKILL_RU, dictionary, 0.88) == "base-verisium-manifestations"
    assert match_clipboard_item(GEM_SUPPORT_RU, dictionary, 0.88) == "base-scouring-flame"
    alias_support = GEM_SUPPORT_RU.replace("Очищающее пламя", "Руннокованые клинки")
    assert match_clipboard_item(alias_support, dictionary, 0.88) == "base-runeforged-blades"


def test_trade_query_for_metadata_level_gem():
    item = parse_item_text(GEM_SKILL_RU)
    plans = build_query_plans(
        item,
        MOD_STATS,
        BaseTypes(),
        "ru",
        selected_filters=[],
        meta={"level": None, "rarity": "gem", "corrupted": False, "base": True},
    )
    assert len(plans) == 1
    query = plans[0].query
    assert query["type"] == "Verisium Manifestations"
    assert query["filters"]["misc_filters"]["filters"]["gem_level"] == {"min": 20, "max": 20}


def test_trade_query_for_kalguuran_skill_gem_searches_level_20_only():
    item = parse_item_text(GEM_SKILL_RU)
    assert item is not None
    plans = build_query_plans(item, MOD_STATS, BaseTypes(), "ru", selected_filters=[])
    assert [plan.name for plan in plans] == ["base"]
    query = plans[0].query
    assert query["type"] == "Verisium Manifestations"
    type_filters = query["filters"]["type_filters"]["filters"]
    assert type_filters["category"] == {"option": "gem.activegem"}
    assert "rarity" not in type_filters
    assert query["filters"]["misc_filters"]["filters"]["gem_level"] == {"min": 20, "max": 20}
    assert query["status"] == {"option": "securable"}


def test_trade_query_for_kalguuran_support_gem_has_no_level_or_rarity_filter():
    item = parse_item_text(GEM_SUPPORT_RU)
    assert item is not None
    plans = build_query_plans(item, MOD_STATS, BaseTypes(), "ru", selected_filters=[])
    assert [plan.name for plan in plans] == ["base"]
    query = plans[0].query
    assert query["type"] == "Scouring Flame"
    type_filters = query["filters"]["type_filters"]["filters"]
    assert type_filters["category"] == {"option": "gem.supportgem"}
    assert "rarity" not in type_filters
    assert "misc_filters" not in query["filters"]


def test_trade_query_for_gem_ignores_mods_from_description():
    item = parse_item_text(GEM_SKILL_RU)
    plans = build_query_plans(item, MOD_STATS, BaseTypes(), "ru")
    assert [plan.name for plan in plans] == ["base"]
    assert "stats" not in plans[0].query


def test_mod_price_checker_searches_kalguuran_skill_gem_on_trade():
    client = FakeClient([{"id": "q1", "total": 3, "result": ["a", "b", "c"]}], listings=LISTINGS)
    checker = ModPriceChecker(mod_stats=MOD_STATS, base_types=BaseTypes(), client=client)
    result = checker.check(
        GEM_SKILL_RU,
        language="ru",
        league="Standard",
        chaos_per_div=20,
        exalted_per_div=300,
        selected_filters=[],
    )
    assert result.error == ""
    assert result.plan == "base"
    assert len(client.searches) == 1
    query = client.searches[0]
    assert query["type"] == "Verisium Manifestations"
    assert query["filters"]["misc_filters"]["filters"]["gem_level"] == {"min": 20, "max": 20}
