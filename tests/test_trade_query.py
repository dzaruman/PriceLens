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
                "Плитка Экспедиции": "Expedition Tablet",
                "Начертанный Ультиматум": "Inscribed Ultimatum",
                "Бария джинна": "Djinn Barya",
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
    assert [plan.name for plan in plans] == ["all_mods", "mods_presence"]
    first = plans[0].query
    assert first["type"] == "Золотое кольцо"
    assert first["filters"]["type_filters"]["filters"]["rarity"]["option"] == "rare"
    stat_filters = first["stats"][0]["filters"]
    assert stat_filters[0] == {
        "id": "explicit.stat_3299347043",
        "disabled": False,
        "value": {"min": 70.0},
    }
    assert "value" not in plans[1].query["stats"][0]["filters"][0]
    assert all(plan.query["type"] == "Золотое кольцо" and "stats" in plan.query for plan in plans)


def test_build_query_plans_relaxes_ilvl_but_keeps_selected_mods():
    item = parse_item_text(RARE_RU)
    plans = build_query_plans(
        item,
        MOD_STATS,
        BASE_TYPES,
        "ru",
        meta={"level": 80, "rarity": "rare", "corrupted": False},
    )
    assert [plan.name for plan in plans] == ["all_mods", "mods_presence", "mods_without_ilvl"]
    relaxed = plans[2].query
    assert relaxed["type"] == "Золотое кольцо"
    assert "ilvl" not in relaxed["filters"].get("type_filters", {}).get("filters", {})
    assert relaxed["filters"]["type_filters"]["filters"]["rarity"]["option"] == "rare"
    assert [entry["id"] for entry in relaxed["stats"][0]["filters"]] == [
        "explicit.stat_3299347043",
        "explicit.stat_3372524247",
    ]
    assert all("value" not in entry for entry in relaxed["stats"][0]["filters"])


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
    assert query["type"] == "Изысканные перчатки"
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
    assert query["name"] == "Суставчатая смерть"
    assert query["type"] == "Изысканные перчатки"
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


def test_base_types_match_hyphenated_and_parenthesized_names(tmp_path):
    import json

    (tmp_path / "base_types.json").write_text(
        json.dumps({"bases": {"ru": {}}, "uniques": {"ru": {}}, "unique_bases": {}}),
        encoding="utf-8",
    )
    (tmp_path / "trade2_bases.json").write_text(
        json.dumps(
            {
                "ru": {
                    "меч бастард": "Bastard Sword",
                    "плитка бездны": "Abyss Tablet",
                    "чародейский расплав уровень 8": "Thaumaturgic Flux (Level 8)",
                }
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    base_types = BaseTypes.from_file(tmp_path / "base_types.json")
    assert base_types.base("Меч-бастард", "ru") == "Bastard Sword"
    assert base_types.base("Плитка Бездны", "ru") == "Abyss Tablet"
    assert base_types.base("Чародейский расплав (Уровень 8)", "ru") == "Thaumaturgic Flux (Level 8)"


def test_base_types_from_file_merges_trade2_uniques_and_unique_bases(tmp_path):
    import json

    (tmp_path / "base_types.json").write_text(
        json.dumps({"bases": {"ru": {}}, "uniques": {"ru": {}}, "unique_bases": {}}),
        encoding="utf-8",
    )
    (tmp_path / "trade2_bases.json").write_text(
        json.dumps(
            {
                "ru": {},
                "uniques_ru": {"ясное небо": "Clear Skies"},
                "unique_bases": {"Clear Skies": "Delirium Tablet"},
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    base_types = BaseTypes.from_file(tmp_path / "base_types.json")
    assert base_types.unique("Ясное небо", "ru") == "Clear Skies"
    assert base_types.unique_base("Clear Skies") == "Delirium Tablet"


def test_resolve_names_use_trade2_names_of_game_language(tmp_path):
    import json

    (tmp_path / "base_types.json").write_text(
        json.dumps({"bases": {"ru": {}}, "uniques": {"ru": {}}, "unique_bases": {}}, ensure_ascii=False),
        encoding="utf-8",
    )
    (tmp_path / "trade2_bases.json").write_text(
        json.dumps(
            {
                "ru": {"алый амулет": "Crimson Amulet", "золотое кольцо": "Gold Ring"},
                "en": {"crimson amulet": "Алый амулет", "gold ring": "Золотое кольцо"},
                "display_ru": {"алый амулет": "Алый амулет", "золотое кольцо": "Золотое кольцо"},
                "display_en": {"crimson amulet": "Crimson Amulet", "gold ring": "Gold Ring"},
                "uniques_ru": {"андвариус": "Andvarius"},
                "uniques_en": {"andvarius": "Андвариус"},
                "unique_bases": {"Andvarius": "Gold Ring"},
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    base_types = BaseTypes.from_file(tmp_path / "base_types.json")

    ru_rare = parse_item_text("Класс предмета: Кольца\nРедкость: Редкий\nТест\nЗолотое кольцо\n")
    assert ru_rare is not None
    assert resolve_names(ru_rare, base_types, "ru") == (None, "Золотое кольцо")

    en_rare = parse_item_text("Item Class: Rings\nRarity: Rare\nTest\nGold Ring\n")
    assert en_rare is not None
    assert resolve_names(en_rare, base_types, "en") == (None, "Gold Ring")

    ru_unique = parse_item_text("Класс предмета: Кольца\nРедкость: Уникальный\nАндвариус\nЗолотое кольцо\n")
    assert ru_unique is not None
    assert resolve_names(ru_unique, base_types, "ru") == ("Андвариус", "Золотое кольцо")

    en_unique = parse_item_text("Item Class: Rings\nRarity: Unique\nAndvarius\nGold Ring\n")
    assert en_unique is not None
    assert resolve_names(en_unique, base_types, "en") == ("Andvarius", "Gold Ring")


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
    assert resolve_names(item, base_types, "ru") == (None, "Меч предков")
    plans = build_query_plans(item, MOD_STATS, base_types, "ru", selected_stat_ids=set())
    assert plans
    assert plans[0].query["type"] == "Меч предков"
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


def test_build_query_plans_uses_global_count_groups_for_stat_kinds():
    item = parse_item_text(RARE_RU)
    plans = build_query_plans(
        item,
        MOD_STATS,
        BASE_TYPES,
        "ru",
        selected_filters=[
            {
                "stat_id": "explicit.stat_3299347043",
                "stat_ids": ["explicit.stat_3299347043", "desecrated.stat_3299347043"],
                "min": 45,
                "max": None,
            },
            {
                "stat_id": "explicit.stat_3372524247",
                "stat_ids": ["explicit.stat_3372524247"],
                "min": 20,
                "max": None,
            },
        ],
    )
    stats = plans[0].query["stats"]
    assert stats[0] == {
        "type": "and",
        "filters": [
            {"id": "explicit.stat_3372524247", "disabled": False, "value": {"min": 20.0}}
        ],
    }
    assert stats[1] == {
        "type": "count",
        "value": {"min": 1},
        "filters": [
            {"id": "explicit.stat_3299347043", "disabled": False, "value": {"min": 45.0}},
            {"id": "desecrated.stat_3299347043", "disabled": False, "value": {"min": 45.0}},
        ],
    }
    assert plans[0].matched == 2


def test_build_query_plans_adds_equipment_dps_filters_from_meta():
    item = parse_item_text(RARE_RU)
    plans = build_query_plans(
        item,
        MOD_STATS,
        BASE_TYPES,
        "ru",
        meta={"equipment": {"dps": {"min": 150}, "pdps": {"min": 60.5}, "edps": {"min": 80}}},
    )
    equipment = plans[0].query["filters"]["equipment_filters"]["filters"]
    assert equipment == {"dps": {"min": 150.0}, "pdps": {"min": 60.5}, "edps": {"min": 80.0}}


def test_build_query_plans_adds_rune_sockets_filter_from_meta():
    item = parse_item_text(RARE_RU)
    plans = build_query_plans(
        item,
        MOD_STATS,
        BASE_TYPES,
        "ru",
        meta={"sockets": 2, "equipment": {"dps": {"min": 150}}},
    )
    equipment = plans[0].query["filters"]["equipment_filters"]["filters"]
    assert equipment == {"dps": {"min": 150.0}, "rune_sockets": {"min": 2}}

    only_sockets = build_query_plans(item, MOD_STATS, BASE_TYPES, "ru", meta={"sockets": "3"})
    assert only_sockets[0].query["filters"]["equipment_filters"]["filters"] == {
        "rune_sockets": {"min": 3}
    }

    for empty in ("", "abc", 0, -1, None):
        plans = build_query_plans(item, MOD_STATS, BASE_TYPES, "ru", meta={"sockets": empty})
        assert "equipment_filters" not in plans[0].query.get("filters", {})



def test_build_query_plans_base_toggle_off_skips_base():
    item = parse_item_text(RARE_RU)
    on_plans = build_query_plans(item, MOD_STATS, BASE_TYPES, "ru", meta={"base": True})
    assert on_plans[0].query["type"] == "Золотое кольцо"

    off_plans = build_query_plans(item, MOD_STATS, BASE_TYPES, "ru", meta={"base": False})
    assert off_plans
    for plan in off_plans:
        assert "type" not in plan.query
        assert "name" not in plan.query
        assert plan.query["filters"]["type_filters"]["filters"]["rarity"]["option"] == "rare"
        assert "stats" in plan.query


def test_build_query_plans_base_toggle_off_for_unique_uses_rarity_only():
    text = RARE_RU.replace("Редкость: Редкий", "Редкость: Уникальный").replace(
        "Гибельный вихрь", "Суставчатая смерть"
    ).replace("Золотое кольцо", "Изысканные перчатки")
    item = parse_item_text(text)
    plans = build_query_plans(item, MOD_STATS, BASE_TYPES, "ru", meta={"base": False})
    assert plans
    assert "name" not in plans[0].query
    assert "type" not in plans[0].query
    assert plans[0].query["filters"]["type_filters"]["filters"]["rarity"]["option"] == "unique"


def test_build_query_plans_adds_item_category_filter_for_rare():
    from pricelens.trade_query import resolve_category

    item = parse_item_text(RARE_RU)
    assert resolve_category(item) == "accessory.ring"
    plans = build_query_plans(item, MOD_STATS, BASE_TYPES, "ru")
    assert plans
    filters = plans[0].query["filters"]["type_filters"]["filters"]
    assert filters["category"] == {"option": "accessory.ring"}
    assert plans[0].query["status"] == {"option": "securable"}


def test_build_query_plans_keeps_category_when_base_search_disabled():
    item = parse_item_text(RARE_RU)
    plans = build_query_plans(item, MOD_STATS, BASE_TYPES, "ru", meta={"base": False})
    assert plans
    for plan in plans:
        assert "type" not in plan.query
        filters = plan.query["filters"]["type_filters"]["filters"]
        assert filters["category"] == {"option": "accessory.ring"}
        assert filters["rarity"]["option"] == "rare"


def test_build_query_plans_gloves_category_even_without_base():
    item = parse_item_text(
        "Класс предмета: Перчатки\nРедкость: Редкий\nУнылый хват\nИзысканные перчатки\n"
        "--------\nУровень предмета: 80\n--------\n+96 к максимуму здоровья\n"
    )
    plans = build_query_plans(
        item, MOD_STATS, BASE_TYPES, "ru", selected_stat_ids=set(), meta={"base": False}
    )
    assert plans
    filters = plans[0].query["filters"]["type_filters"]["filters"]
    assert filters["category"] == {"option": "armour.gloves"}


def test_build_query_plans_searches_instant_buyout_only():
    item = parse_item_text(RARE_RU)
    plans = build_query_plans(item, MOD_STATS, BASE_TYPES, "ru", meta={"base": False})
    assert plans
    assert all(plan.query["status"] == {"option": "securable"} for plan in plans)


def test_resolve_category_english_and_unknown():
    from pricelens.trade_query import resolve_category

    gloves = parse_item_text("Item Class: Gloves\nRarity: Rare\nFoo\nOrnate Gauntlets\n")
    assert gloves is not None and resolve_category(gloves) == "armour.gloves"
    unknown = parse_item_text("Item Class: Something Strange\nRarity: Rare\nFoo\nBar\n")
    assert unknown is not None and resolve_category(unknown) is None


TABLET_RU = """Класс предмета: Плитки
Редкость: Редкий
Фантастический эдикт
Плитка Экспедиции
--------
Уровень предмета: 82
--------
Добавляет калгууранскую экспедицию на карту
Осталось зарядов - 10
--------
"""


def test_build_query_plans_for_tablet_keeps_remaining_uses_filter():
    from pricelens.trade_query import TABLET_USES_STAT_ID

    item = parse_item_text(TABLET_RU)
    assert item is not None and item.uses_remaining == 10
    plans = build_query_plans(item, MOD_STATS, BASE_TYPES, "ru", selected_filters=[])
    assert [plan.name for plan in plans] == ["base"]
    query = plans[0].query
    assert query["type"] == "Плитка Экспедиции"
    assert query["filters"]["type_filters"]["filters"]["category"] == {"option": "map.tablet"}
    assert query["stats"] == [
        {
            "type": "and",
            "filters": [
                {
                    "id": TABLET_USES_STAT_ID,
                    "disabled": False,
                    "value": {"min": 10, "max": 10},
                }
            ],
        }
    ]


def test_build_query_plans_for_tablet_english_uses_remaining():
    item = parse_item_text(
        "Item Class: Tablets\n"
        "Rarity: Rare\n"
        "Mythic Liturgy\n"
        "Expedition Tablet\n"
        "--------\n"
        "Item Level: 82\n"
        "--------\n"
        "Adds a Kalguuran Expedition to a Map\n"
        "7 uses remaining\n"
    )
    assert item is not None and item.uses_remaining == 7
    plans = build_query_plans(item, MOD_STATS, BASE_TYPES, "en", selected_filters=[])
    assert [plan.name for plan in plans] == ["base"]
    usage = plans[0].query["stats"][-1]["filters"][0]
    assert usage == {
        "id": "pseudo.pseudo_number_of_uses_remaining",
        "disabled": False,
        "value": {"min": 7, "max": 7},
    }


def test_build_query_plans_for_tablet_always_searches_selected_base():
    item = parse_item_text(TABLET_RU)
    assert item is not None
    for meta in ({"base": False}, {"base": True}, {"rarity": "rare", "base": False}):
        plans = build_query_plans(item, MOD_STATS, BASE_TYPES, "ru", selected_filters=[], meta=meta)
        assert plans
        assert all(plan.query.get("type") == "Плитка Экспедиции" for plan in plans)


def test_build_query_plans_for_tablet_ignores_item_level():
    item = parse_item_text(TABLET_RU)
    assert item is not None
    for meta in (
        {"level": 82, "rarity": "rare", "corrupted": False},
        {"level": 82, "rarity": "rare", "corrupted": False, "tablet": True},
    ):
        plans = build_query_plans(item, MOD_STATS, BASE_TYPES, "ru", selected_filters=[], meta=meta)
        assert plans
        for plan in plans:
            filters = plan.query.get("filters", {})
            assert "ilvl" not in filters.get("type_filters", {}).get("filters", {})
            assert plan.query.get("type") == "Плитка Экспедиции"


def test_build_query_plans_without_tablet_uses_has_no_usage_filter():
    item = parse_item_text(RARE_RU)
    plans = build_query_plans(item, MOD_STATS, BASE_TYPES, "ru")
    assert not any("uses" in plan.name for plan in plans)
    assert not any("pseudo_number_of_uses_remaining" in str(plan.query) for plan in plans)


def test_build_query_plans_tablet_uses_selected_charges_filter_once():
    from pricelens.trade_query import TABLET_USES_STAT_ID

    item = parse_item_text(TABLET_RU)
    assert item is not None
    plans = build_query_plans(
        item,
        MOD_STATS,
        BASE_TYPES,
        "ru",
        selected_filters=[
            {
                "stat_id": TABLET_USES_STAT_ID,
                "stat_ids": [TABLET_USES_STAT_ID],
                "min": 10.0,
                "max": 10.0,
            }
        ],
        meta={"tablet": True, "base": False, "rarity": "rare", "corrupted": False},
    )
    assert [plan.name for plan in plans] == ["all_mods", "mods_presence"]
    for plan in plans:
        query = plan.query
        assert query["type"] == "Плитка Экспедиции"
        usage_entries = [
            entry
            for group in query["stats"]
            for entry in group.get("filters", [])
            if entry.get("id") == TABLET_USES_STAT_ID
        ]
        assert len(usage_entries) == 1


def test_build_query_plans_tablet_ui_manages_unchecked_charges_filter():
    item = parse_item_text(TABLET_RU)
    assert item is not None
    plans = build_query_plans(
        item,
        MOD_STATS,
        BASE_TYPES,
        "ru",
        selected_filters=[],
        meta={"tablet": True, "base": False, "rarity": "rare", "corrupted": False},
    )
    assert plans
    assert all("stats" not in plan.query for plan in plans)
    assert all(plan.query.get("type") == "Плитка Экспедиции" for plan in plans)


def test_build_query_plans_adds_unidentified_filter_from_meta():
    item = parse_item_text(RARE_RU)
    plans = build_query_plans(
        item,
        MOD_STATS,
        BASE_TYPES,
        "ru",
        selected_stat_ids=set(),
        meta={"unidentified": True, "rarity": "rare"},
    )
    query = plans[0].query
    assert query["filters"]["misc_filters"]["filters"]["identified"] == {"option": "false"}
    assert "corrupted" not in query["filters"]["misc_filters"]["filters"]

    identified = build_query_plans(
        item,
        MOD_STATS,
        BASE_TYPES,
        "ru",
        selected_stat_ids=set(),
        meta={"unidentified": False, "rarity": "rare"},
    )
    assert "misc_filters" not in identified[0].query.get("filters", {})


def test_build_query_plans_marks_item_flag_unidentified():
    item = parse_item_text(RARE_RU + "--------\nНеопознано\n")
    assert item is not None and item.identified is False
    plans = build_query_plans(item, MOD_STATS, BASE_TYPES, "ru", selected_stat_ids=set())
    query = plans[0].query
    assert query["filters"]["misc_filters"]["filters"]["identified"] == {"option": "false"}


def test_build_query_plans_currency_searches_base_without_rarity_filter():
    cases = (
        (
            "Класс предмета: Начертанные Ультиматумы\n"
            "Редкость: Валюта\n"
            "Начертанный Ультиматум\n"
            "--------\n"
            "Уровень области: 80\n"
            "Число испытаний: 10\n"
            "Трусливый\n"
            "--------\n"
            "Уровень предмета: 81\n",
            "Начертанный Ультиматум",
        ),
        (
            "Класс предмета: Монеты испытаний\n"
            "Редкость: Валюта\n"
            "Бария джинна\n"
            "--------\n"
            "Уровень области: 80\n"
            "--------\n"
            "Уровень предмета: 81\n",
            "Бария джинна",
        ),
    )
    for text, expected_type in cases:
        item = parse_item_text(text)
        assert item is not None and item.rarity == "currency"
        for base_flag in (False, True):
            plans = build_query_plans(
                item,
                MOD_STATS,
                BASE_TYPES,
                "ru",
                selected_filters=[],
                meta={
                    "base": base_flag,
                    "rarity": "currency",
                    "level": 81,
                    "corrupted": False,
                    "unidentified": False,
                },
            )
            assert [plan.name for plan in plans] == ["base"]
            query = plans[0].query
            assert query["type"] == expected_type
            type_filters = query["filters"]["type_filters"]["filters"]
            assert "rarity" not in type_filters
            assert type_filters["ilvl"] == {"min": 81}
