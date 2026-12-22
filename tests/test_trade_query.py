from pricelens.item_text import parse_item_text
from pricelens.mod_stats import BaseTypes, ModStats
from pricelens.price_estimate import estimate_from_listings, price_to_div
from pricelens.trade_query import build_query_plans, match_mods, resolve_names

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

UNIQUE_EN = """Item Class: Foci
Rarity: Unique
The Eternal Spark
Crystal Focus
--------
Item Level: 81
--------
{ Unique Modifier — Defences }
56% increased Energy Shield
{ Unique Modifier — Mana }
+26% to Lightning Resistance
"""

MOD_STATS = ModStats(
    {
        "stats": [
            {
                "id": "base_maximum_life",
                "better": 1,
                "matchers": {"ru": ["# к максимуму здоровья"], "en": ["# to maximum life"]},
                "ids": {"explicit": "explicit.stat_3299347043", "implicit": "implicit.stat_3299347043"},
            },
            {
                "id": "base_fire_damage_resistance_%",
                "better": 1,
                "matchers": {"ru": ["#% к сопротивлению огню"], "en": ["#% to fire resistance"]},
                "ids": {"explicit": "explicit.stat_3372524247"},
            },
            {
                "id": "local_energy_shield_+%",
                "better": 1,
                "matchers": {"ru": ["#% повышение энергетического щита"], "en": ["#% increased energy shield"]},
                "ids": {"explicit": "explicit.stat_4015621042"},
            },
            {
                "id": "base_lightning_damage_resistance_%",
                "better": 1,
                "matchers": {"ru": ["#% к сопротивлению молнии"], "en": ["#% to lightning resistance"]},
                "ids": {"explicit": "explicit.stat_1671376347"},
            },
            {
                "id": "base_cold_damage_resistance_%",
                "better": 1,
                "matchers": {"ru": ["#% к сопротивлению холоду"], "en": ["#% to cold resistance"]},
                "ids": {"explicit": "explicit.stat_4220027924"},
            },
        ]
    }
)

BASE_TYPES = BaseTypes(
    {
        "bases": {
            "ru": {
                "Золотое кольцо": "Gold Ring",
                "Изысканные перчатки": "Ornate Gauntlets",
                "Crystal Focus": "Crystal Focus",
            }
        },
        "uniques": {"ru": {"Суставчатая смерть": "Death Articulated"}},
        "unique_bases": {"Death Articulated": "Ornate Gauntlets"},
    }
)


def test_match_mods_matches_russian_mods_with_trade_ids():
    item = parse_item_text(RARE_RU)
    filters = match_mods(item, MOD_STATS, "ru")
    assert [f.stat_id for f in filters] == ["explicit.stat_3299347043", "explicit.stat_3372524247"]
    assert [f.value for f in filters] == [70, 30]


def test_build_query_plans_for_rare_builds_progressive_queries():
    item = parse_item_text(RARE_RU)
    plans = build_query_plans(item, MOD_STATS, BASE_TYPES, "ru")
    assert [plan.name for plan in plans] == ["all_mods", "mods_presence", "base"]
    first = plans[0].query
    assert first["type"] == "Gold Ring"
    assert first["filters"]["type_filters"]["filters"]["rarity"]["option"] == "rare"
    stat_filters = first["stats"][0]["filters"]
    assert stat_filters[0] == {
        "id": "explicit.stat_3299347043",
        "disabled": False,
        "value": {"min": 70.0},
    }
    assert "value" not in plans[1].query["stats"][0]["filters"][0]
    assert "stats" not in plans[2].query


def test_build_query_plans_for_unique_uses_name_and_base():
    item = parse_item_text(UNIQUE_EN)
    plans = build_query_plans(item, MOD_STATS, BASE_TYPES, "en")
    assert plans
    first = plans[0].query
    assert first["name"] == "The Eternal Spark"
    assert first["type"] == "Crystal Focus"
    assert "type_filters" not in first.get("filters", {})


def test_resolve_names_returns_none_for_unknown_russian_base():
    item = parse_item_text(RARE_RU)
    item.base_type = "Неизвестное кольцо"
    assert resolve_names(item, BASE_TYPES, "ru") == (None, None)
    assert build_query_plans(item, MOD_STATS, BASE_TYPES, "ru") == []


def test_unique_with_unknown_name_uses_unique_rarity_filter():
    from pricelens.trade_query import build_query_plans as build

    item = parse_item_text(
        "Класс предмета: Перчатки\nРедкость: Уникальный\nНеизвестный хват\nИзысканные перчатки\n"
    )
    assert item is not None and item.is_unique
    plans = build(item, MOD_STATS, BASE_TYPES, "ru", selected_stat_ids=set())
    assert plans
    query = plans[0].query
    assert query["type"] == "Ornate Gauntlets"
    assert query["filters"]["type_filters"]["filters"]["rarity"]["option"] == "unique"
    assert "name" not in query


def test_unique_known_name_uses_name_and_type_without_rarity_filter():
    from pricelens.trade_query import build_query_plans as build

    item = parse_item_text(
        "Класс предмета: Перчатки\nРедкость: Уникальный\nСуставчатая смерть\nИзысканные перчатки\n"
    )
    assert item is not None and item.is_unique
    plans = build(item, MOD_STATS, BASE_TYPES, "ru", selected_stat_ids=set())
    assert plans
    query = plans[0].query
    assert query["name"] == "Death Articulated"
    assert query["type"] == "Ornate Gauntlets"
    assert "filters" not in query


def test_base_types_from_file_merges_ru_names_fallback(tmp_path):
    import json

    (tmp_path / "base_types.json").write_text(
        json.dumps({"bases": {"ru": {}}, "uniques": {"ru": {}}, "unique_bases": {}}),
        encoding="utf-8",
    )
    (tmp_path / "ru_names.json").write_text(
        json.dumps(
            {"items": {"gold-ring": {"name_en": "Gold Ring", "name_ru": "Золотое кольцо"}}},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    base_types = BaseTypes.from_file(tmp_path / "base_types.json")
    assert base_types.base("Золотое кольцо", "ru") == "Gold Ring"
    assert base_types.unique("Золотое кольцо", "ru") == "Gold Ring"


def test_base_types_from_file_merges_trade2_bases_fallback(tmp_path):
    import json

    (tmp_path / "base_types.json").write_text(
        json.dumps({"bases": {"ru": {}}, "uniques": {"ru": {}}, "unique_bases": {}}),
        encoding="utf-8",
    )
    (tmp_path / "trade2_bases.json").write_text(
        json.dumps({"ru": {"меч предков": "Ancestral Sword"}}, ensure_ascii=False),
        encoding="utf-8",
    )
    base_types = BaseTypes.from_file(tmp_path / "base_types.json")
    assert base_types.base("Меч предков", "ru") == "Ancestral Sword"


def test_ancestral_sword_base_resolves_from_trade2_cache():
    import json
    from pathlib import Path

    cache_dir = Path(__file__).resolve().parent.parent / "cache"
    if not (cache_dir / "trade2_bases.json").exists():
        return
    base_types = BaseTypes.from_file(cache_dir / "base_types.json")
    item = parse_item_text(
        "Класс предмета: Двуручные мечи\n"
        "Редкость: Редкий\n"
        "Вражеский секач\n"
        "Меч предков\n"
        "--------\n"
        "Осквернено\n"
    )
    assert item is not None
    assert resolve_names(item, base_types, "ru") == (None, "Ancestral Sword")
    plans = build_query_plans(item, MOD_STATS, base_types, "ru", selected_stat_ids=set())
    assert plans
    assert plans[0].query["type"] == "Ancestral Sword"
    assert plans[0].query["filters"]["type_filters"]["filters"]["rarity"]["option"] == "rare"


def test_price_to_div_converts_trade_currencies():
    assert price_to_div({"listing": {"price": {"amount": 2, "currency": "divine"}}}, 20, 300) == 2
    assert price_to_div({"listing": {"price": {"amount": 40, "currency": "chaos"}}}, 20, 300) == 2
    assert price_to_div({"listing": {"price": {"amount": 600, "currency": "exalted"}}}, 20, 300) == 2
    assert price_to_div({"listing": {"price": {"amount": 1, "currency": "mirror"}}}, 20, 300) is None
    assert price_to_div({"listing": {}}, 20, 300) is None


def test_estimate_from_listings_returns_median_and_drops_price_fixer():
    listings = [
        {"listing": {"price": {"amount": 0.1, "currency": "divine"}}},
        {"listing": {"price": {"amount": 20, "currency": "chaos"}}},
        {"listing": {"price": {"amount": 25, "currency": "chaos"}}},
        {"listing": {"price": {"amount": 30, "currency": "chaos"}}},
        {"listing": {"price": {"amount": 35, "currency": "chaos"}}},
    ]
    estimate = estimate_from_listings(listings, chaos_per_div=20, exalted_per_div=300)
    assert estimate["min_div"] == 1.0
    assert estimate["median_div"] == 1.375
    assert estimate["sample_size"] == 4


def test_estimate_from_listings_returns_none_without_valid_prices():
    assert estimate_from_listings([], 20, 300) is None
    assert estimate_from_listings([{"listing": {"price": {"amount": 0, "currency": "chaos"}}}], 20, 300) is None
