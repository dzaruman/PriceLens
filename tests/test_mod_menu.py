from pricelens.item_text import parse_item_text
from pricelens.mod_menu import (
    build_mod_options,
    default_info_text,
    selected_filters,
    selected_stat_ids,
)
from pricelens.mod_pricing import ModPriceChecker, ModPriceResult, summarize_listings
from pricelens.mod_stats import BaseTypes, ModStats
from pricelens.trade_query import build_query_plans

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


def test_build_mod_options_marks_matched_and_unmatched_mods():
    item = parse_item_text(RARE_RU)
    options = build_mod_options(item, MOD_STATS, "ru")
    assert [option.text for option in options] == [
        "+70 к максимуму здоровья",
        "+30% к сопротивлению огню",
    ]
    assert [option.stat_id for option in options] == [
        "explicit.stat_3299347043",
        "explicit.stat_3372524247",
    ]
    assert all(option.matched and option.selected for option in options)

    unknown = parse_item_text(RARE_RU.replace("+70 к максимуму здоровья", "+70 к максимуму маны"))
    options = build_mod_options(unknown, MOD_STATS, "ru")
    assert options[0].matched is False
    assert options[0].selected is False
    assert options[1].matched is True


def test_build_mod_options_includes_tablet_charges_filter():
    from pricelens.trade_query import TABLET_USES_STAT_ID

    item = parse_item_text(
        "Класс предмета: Плитки\n"
        "Редкость: Редкий\n"
        "Фантастический эдикт\n"
        "Плитка Экспедиции\n"
        "--------\n"
        "Уровень предмета: 82\n"
        "--------\n"
        "Добавляет калгууранскую экспедицию на карту\n"
        "Осталось зарядов - 10\n"
    )
    assert item is not None
    options = build_mod_options(item, MOD_STATS, "ru")
    charges = [option for option in options if option.text == "Осталось зарядов - 10"]
    assert len(charges) == 1
    option = charges[0]
    assert option.matched is True
    assert option.selected is True
    stat = option.stats[0]
    assert stat.stat_id == TABLET_USES_STAT_ID
    assert stat.min_text == "8"
    assert stat.max_text == "10"
    assert stat.selected is True
    filters = selected_filters(options)
    usage = [entry for entry in filters if entry.get("stat_id") == TABLET_USES_STAT_ID]
    assert usage == [
        {
            "stat_id": TABLET_USES_STAT_ID,
            "stat_ids": [TABLET_USES_STAT_ID],
            "min": 8.0,
            "max": 10.0,
        }
    ]

    en_item = parse_item_text(
        "Item Class: Tablets\n"
        "Rarity: Rare\n"
        "Mythic Liturgy\n"
        "Expedition Tablet\n"
        "--------\n"
        "Adds a Kalguuran Expedition to a Map\n"
        "7 uses remaining\n"
    )
    assert en_item is not None
    en_options = build_mod_options(en_item, MOD_STATS, "en")
    en_charges = [option for option in en_options if option.text == "7 uses remaining"]
    assert len(en_charges) == 1
    assert en_charges[0].stats[0].min_text == "6"
    assert en_charges[0].stats[0].max_text == "7"


def test_selected_stat_ids_returns_only_checked_matched_mods():
    item = parse_item_text(RARE_RU)
    options = build_mod_options(item, MOD_STATS, "ru")
    options[0].selected = False
    assert selected_stat_ids(options) == {"explicit.stat_3372524247"}
    options[1].selected = False
    assert selected_stat_ids(options) == set()


def test_build_query_plans_filters_by_selected_stat_ids():
    item = parse_item_text(RARE_RU)
    plans = build_query_plans(
        item,
        MOD_STATS,
        BASE_TYPES,
        "ru",
        selected_stat_ids={"explicit.stat_3372524247"},
    )
    assert [plan.name for plan in plans] == ["all_mods", "mods_presence"]
    stat_ids = [entry["id"] for entry in plans[0].query["stats"][0]["filters"]]
    assert stat_ids == ["explicit.stat_3372524247"]
    assert plans[0].matched == 1
    assert all("stats" in plan.query for plan in plans)


def test_mod_stats_match_respects_rune_kind():
    stats = ModStats(
        {
            "stats": [
                {
                    "id": "attack_minimum_added_physical_damage",
                    "better": 1,
                    "matchers": {"ru": ["добавляет от # до # физического урона к атакам"]},
                    "ids": {
                        "explicit": "explicit.stat_3032590688",
                        "rune": "rune.stat_3032590688",
                        "desecrated": "desecrated.stat_3032590688",
                    },
                }
            ]
        }
    )
    assert stats.match("Добавляет от 5 до 12 физического урона к атакам", "ru", "rune").stat_id == "rune.stat_3032590688"
    assert stats.match("Добавляет от 9 до 16 физического урона к атакам", "ru", "explicit").stat_id == "explicit.stat_3032590688"
    assert stats.match("Добавляет от 9 до 16 физического урона к атакам", "ru", "desecrated").stat_id == "desecrated.stat_3032590688"
    assert [match.kind for match in stats.lookup("Добавляет от 9 до 16 физического урона к атакам", "ru")] == [
        "explicit",
        "rune",
        "desecrated",
    ]


def test_mod_stats_match_falls_back_to_other_language():
    stats = ModStats(
        {
            "stats": [
                {
                    "id": "base_maximum_life",
                    "better": 1,
                    "matchers": {"en": ["# to maximum life"]},
                    "ids": {"explicit": "explicit.stat_3299347043"},
                }
            ]
        }
    )
    match = stats.match("+70 to maximum Life", "ru", "explicit")
    assert match is not None
    assert match.stat_id == "explicit.stat_3299347043"


def test_build_query_plans_with_empty_selection_returns_base_only():
    item = parse_item_text(RARE_RU)
    plans = build_query_plans(item, MOD_STATS, BASE_TYPES, "ru", selected_stat_ids=set())
    assert [plan.name for plan in plans] == ["base"]
    assert "stats" not in plans[0].query


class FakeClient:
    def __init__(self, search_responses=(), listings=None):
        self.search_responses = list(search_responses)
        self.listings = listings or []
        self.searches = []
        self.last_error = ""
        self.league = ""

    def search(self, query):
        self.searches.append(query)
        if self.search_responses:
            return self.search_responses.pop(0)
        return {"id": f"q{len(self.searches)}", "total": 3, "result": ["a"]}

    def fetch(self, ids, query_id):
        return self.listings


def test_check_searches_only_selected_mods_and_separates_cache():
    listings = [
        {"listing": {"price": {"amount": 40, "currency": "chaos"}}},
        {"listing": {"price": {"amount": 60, "currency": "chaos"}}},
    ]
    client = FakeClient(listings=listings)
    checker = ModPriceChecker(mod_stats=MOD_STATS, base_types=BASE_TYPES, client=client)

    first = checker.check(
        RARE_RU,
        language="ru",
        league="Standard",
        chaos_per_div=20,
        selected_stat_ids={"explicit.stat_3299347043"},
    )
    first_ids = [entry["id"] for entry in client.searches[0]["stats"][0]["filters"]]
    assert first_ids == ["explicit.stat_3299347043"]
    assert first.matched_mods == 1

    second = checker.check(
        RARE_RU,
        language="ru",
        league="Standard",
        chaos_per_div=20,
        selected_stat_ids={"explicit.stat_3372524247"},
    )
    second_ids = [entry["id"] for entry in client.searches[1]["stats"][0]["filters"]]
    assert second_ids == ["explicit.stat_3372524247"]
    assert second.matched_mods == 1
    assert len(client.searches) == 2
    assert second.cached is False


def test_default_info_text_reports_listings_and_matched_mods():
    result = ModPriceResult(total=5, matched_mods=1, total_mods=2, plan="all_mods")
    assert default_info_text(result, "ru") == "Лотов: 5 · Модов: 1/2"
    assert default_info_text(result, "en") == "Listings: 5 · Mods: 1/2"
    base = ModPriceResult(total=5, matched_mods=0, total_mods=2, plan="base")
    assert default_info_text(base, "ru") == "Лотов: 5 · Модов: 0/2 · Без модов"


def test_build_mod_options_prefills_value_bounds_from_roll():
    item = parse_item_text(RARE_RU)
    options = build_mod_options(item, MOD_STATS, "ru")
    assert options[0].min_text == "63"
    assert options[0].max_text == ""


TABLET_VALUES_RU = (
    "Класс предмета: Плитки\n"
    "Редкость: Редкий\n"
    "Небесный миф\n"
    "Заражённая плитка\n"
    "--------\n"
    "Уровень предмета: 80\n"
    "--------\n"
    "Добавляет Заражение на карту\n"
    "Осталось зарядов - 10\n"
    "--------\n"
    "12% увеличение эффективности монстров\n"
    "--------\n"
)

TABLET_VALUE_STATS = ModStats(
    {
        "stats": [
            {
                "id": "map_monster_effectiveness_+%",
                "better": 1,
                "matchers": {"ru": ["#% увеличение эффективности монстров"]},
                "ids": {"explicit": "explicit.stat_2065500219"},
            }
        ]
    }
)


def test_tablet_mod_options_discount_values_by_twenty_percent():
    item = parse_item_text(TABLET_VALUES_RU)
    assert item is not None
    options = build_mod_options(item, TABLET_VALUE_STATS, "ru")
    mod = next(option for option in options if option.text == "12% увеличение эффективности монстров")
    assert mod.stats[0].min_text == "10"
    assert mod.stats[0].max_text == ""

    # Обычные предметы по-прежнему снимают 10 %.
    ring = parse_item_text(RARE_RU)
    ring_options = build_mod_options(ring, MOD_STATS, "ru")
    assert ring_options[0].min_text == "63"


DESECRATED_HYBRID_RU = """Класс предмета: Двуручные мечи
Редкость: Редкий
Вражеский секач
Меч предков
--------
Уровень предмета: 77
--------
{ Префикс "Гладиаторский" (Уровень: 6) — Урон, Физический, Атака }
29(25-34)% увеличение физического урона
--------
{ Очернённый префикс "Точный" (Уровень: 8) — Урон, Физический, Атака }
45(40-49)% увеличение физического урона
+70(60-79) к меткости
--------
Осквернено
"""

HYBRID_STATS = ModStats(
    {
        "stats": [
            {
                "id": "local_physical_damage_+%",
                "better": 1,
                "matchers": {"ru": ["#% увеличение физического урона"]},
                "ids": {
                    "explicit": "explicit.stat_phys",
                    "desecrated": "desecrated.stat_phys",
                },
            },
            {
                "id": "local_accuracy_rating",
                "better": 1,
                "matchers": {"ru": ["# к меткости"]},
                "ids": {
                    "explicit": "explicit.stat_acc",
                    "desecrated": "desecrated.stat_acc",
                },
            },
        ]
    }
)


def test_build_mod_options_groups_hybrid_mod_into_one_block():
    from pricelens import mod_menu

    item = parse_item_text(DESECRATED_HYBRID_RU)
    options = build_mod_options(item, HYBRID_STATS, "ru")
    assert len(options) == 2
    hybrid = options[1]
    assert hybrid.kind == "desecrated"
    assert hybrid.affix == "prefix"
    assert hybrid.tier == 8
    assert [stat.text for stat in hybrid.stats] == [
        "45% увеличение физического урона",
        "+70 к меткости",
    ]
    assert [stat.stat_id for stat in hybrid.stats] == [
        "desecrated.stat_phys",
        "desecrated.stat_acc",
    ]
    assert hybrid.matched is True
    assert hybrid.selected is True
    assert [stat.min_text for stat in hybrid.stats] == ["41", "63"]

    filters = selected_filters(options)
    assert filters == [
        {
            "stat_id": "explicit.stat_phys",
            "stat_ids": ["explicit.stat_phys"],
            "min": 27.0,
            "max": None,
        },
        {
            "stat_id": "desecrated.stat_phys",
            "stat_ids": ["desecrated.stat_phys"],
            "min": 41.0,
            "max": None,
        },
        {
            "stat_id": "desecrated.stat_acc",
            "stat_ids": ["desecrated.stat_acc"],
            "min": 63.0,
            "max": None,
        },
    ]
    assert selected_stat_ids(options) == {
        "explicit.stat_phys",
        "desecrated.stat_phys",
        "explicit.stat_acc",
        "desecrated.stat_acc",
    }

    hybrid.selected = False
    assert selected_filters(options) == [
        {
            "stat_id": "explicit.stat_phys",
            "stat_ids": ["explicit.stat_phys"],
            "min": 27.0,
            "max": None,
        }
    ]

    hybrid.selected = True
    for stat in hybrid.stats:
        stat.selected = True
    hybrid.stats[1].selected = False
    assert selected_filters(options) == [
        {
            "stat_id": "explicit.stat_phys",
            "stat_ids": ["explicit.stat_phys"],
            "min": 27.0,
            "max": None,
        },
        {
            "stat_id": "desecrated.stat_phys",
            "stat_ids": ["desecrated.stat_phys"],
            "min": 41.0,
            "max": None,
        },
    ]
    assert selected_stat_ids(options) == {
        "explicit.stat_phys",
        "desecrated.stat_phys",
    }

    hybrid.stats[0].selected = False
    hybrid.stats[1].selected = True
    assert selected_filters(options) == [
        {
            "stat_id": "explicit.stat_phys",
            "stat_ids": ["explicit.stat_phys"],
            "min": 27.0,
            "max": None,
        },
        {
            "stat_id": "desecrated.stat_acc",
            "stat_ids": ["desecrated.stat_acc"],
            "min": 63.0,
            "max": None,
        },
    ]

    menu = object.__new__(mod_menu.ModMenuWindow)
    menu._language = "ru"
    assert menu._meta_text(hybrid) == "очернённый префикс · ур. 8"
    assert menu._meta_text(options[0]) == "префикс · ур. 6"


def test_selected_filters_parses_min_max_and_skips_unmatched():
    item = parse_item_text(RARE_RU)
    options = build_mod_options(item, MOD_STATS, "ru")
    options[0].min_text = "50"
    options[0].max_text = "90,5"
    filters = selected_filters(options)
    assert filters == [
        {
            "stat_id": "explicit.stat_3299347043",
            "stat_ids": ["explicit.stat_3299347043"],
            "min": 50.0,
            "max": 90.5,
        },
        {
            "stat_id": "explicit.stat_3372524247",
            "stat_ids": ["explicit.stat_3372524247"],
            "min": 27.0,
            "max": None,
        },
    ]
    options[1].selected = False
    assert len(selected_filters(options)) == 1


def test_build_query_plans_uses_manual_min_max():
    item = parse_item_text(RARE_RU)
    plans = build_query_plans(
        item,
        MOD_STATS,
        BASE_TYPES,
        "ru",
        selected_stat_ids={"explicit.stat_3299347043"},
        stat_values={"explicit.stat_3299347043": {"min": 50, "max": 90}},
    )
    assert plans[0].name == "all_mods"
    assert plans[0].query["stats"][0]["filters"][0]["value"] == {"min": 50.0, "max": 90.0}
    assert "value" not in plans[1].query["stats"][0]["filters"][0]


def test_check_applies_stat_values_and_returns_listing_rows():
    listings = [
        {
            "listing": {
                "price": {"amount": 2, "currency": "divine"},
                "indexed": "2026-12-22T10:15:00Z",
                "account": {"name": "SellerOne"},
            },
            "item": {"ilvl": 82},
        },
        {
            "listing": {
                "price": {"amount": 40, "currency": "chaos"},
                "indexed": "2026-12-21T09:00:00Z",
                "account": {"name": "SellerTwo"},
            },
            "item": {"ilvl": 80},
        },
    ]
    client = FakeClient(listings=listings)
    checker = ModPriceChecker(mod_stats=MOD_STATS, base_types=BASE_TYPES, client=client)
    result = checker.check(
        RARE_RU,
        language="ru",
        league="Standard",
        chaos_per_div=20,
        selected_stat_ids={"explicit.stat_3299347043"},
        stat_values={"explicit.stat_3299347043": {"min": 50, "max": 90}},
    )
    sent = client.searches[0]["stats"][0]["filters"][0]
    assert sent["value"] == {"min": 50.0, "max": 90.0}
    assert [row["seller"] for row in result.listings] == ["SellerOne", "SellerTwo"]
    assert result.listings[0]["price"] == "2 Божественная сфера"
    assert result.listings[0]["ilvl"] == 82


def test_summarize_listings_extracts_columns():
    rows = summarize_listings(
        [
            {
                "listing": {
                    "price": {"amount": 1.5, "currency": "divine"},
                    "indexed": "2026-12-22T10:15:00Z",
                    "account": {"name": "Alice"},
                },
                "item": {
                    "ilvl": 90,
                    "name": "Grim Loop",
                    "typeLine": "Gold Ring",
                    "rarity": "rare",
                    "explicitMods": ["+70 to maximum Life", "+30% to Fire Resistance"],
                    "corrupted": True,
                },
            }
        ]
    )
    assert rows[0]["price"] == "1.5 Божественная сфера"
    assert rows[0]["ilvl"] == 90
    assert rows[0]["indexed"] == "2026-12-22T10:15:00Z"
    assert rows[0]["seller"] == "Alice"
    preview = rows[0]["preview"]
    assert preview["name"] == "Grim Loop"
    assert preview["base"] == "Gold Ring"
    assert preview["rarity"] == "rare"
    assert [mod["text"] for mod in preview["mods"]] == [
        "+70 to maximum Life",
        "+30% to Fire Resistance",
        "Осквернено",
    ]


def test_summarize_listings_preview_includes_armour_stats_with_augments():
    rows = summarize_listings(
        [
            {
                "listing": {
                    "price": {"amount": 1, "currency": "divine"},
                    "account": {"name": "Seller"},
                },
                "item": {
                    "name": "Brood Suit",
                    "typeLine": "Austere Garb",
                    "baseType": "Austere Garb",
                    "rarity": "rare",
                    "ilvl": 82,
                    "properties": [
                        {"name": "[Armour]", "values": [["84", 0]]},
                        {"name": "[Evasion|Evasion Rating]", "values": [["77", 0]]},
                        {"name": "[EnergyShield|Energy Shield]", "values": [["65", 0]]},
                    ],
                    "extended": {"ar": 101, "ar_aug": True, "ev": 92, "ev_aug": True, "es": 78, "es_aug": True},
                },
            }
        ],
        language="ru",
    )
    stats = {entry["key"]: (entry["label"], entry["value"]) for entry in rows[0]["preview"]["stats"]}
    assert stats == {
        "ar": ("Броня", "101"),
        "ev": ("Уклонение", "92"),
        "es": ("Энергетический щит", "78"),
    }


def test_summarize_listings_preview_includes_weapon_dps_and_attack_speed():
    rows = summarize_listings(
        [
            {
                "listing": {
                    "price": {"amount": 1, "currency": "exalted"},
                    "account": {"name": "Seller"},
                },
                "item": {
                    "name": "Empyrean Saw",
                    "typeLine": "Montante",
                    "baseType": "Montante",
                    "rarity": "rare",
                    "ilvl": 77,
                    "properties": [
                        {"name": "[Physical] Damage", "values": [["67-100", 0]]},
                        {"name": "[Critical|Critical Hit] Chance", "values": [["6.50%", 0]]},
                        {"name": "Attacks per Second", "values": [["1.15", 0]]},
                    ],
                    "extended": {"dps": 150.08, "pdps": 115, "edps": 35.07},
                },
            }
        ],
        language="ru",
    )
    stats = {entry["key"]: (entry["label"], entry["value"]) for entry in rows[0]["preview"]["stats"]}
    assert stats == {
        "dps": ("ДПС", "150.1"),
        "pdps": ("Физ. ДПС", "115"),
        "edps": ("Стих. ДПС", "35.1"),
        "aps": ("Скорость атаки", "1.15"),
        "crit": ("Шанс крит. попадания", "6.50%"),
    }


def test_summarize_listings_preview_stats_use_english_labels():
    rows = summarize_listings(
        [
            {
                "listing": {"price": {"amount": 1, "currency": "divine"}, "account": {"name": "Seller"}},
                "item": {
                    "name": "Brood Suit",
                    "typeLine": "Austere Garb",
                    "rarity": "rare",
                    "properties": [{"name": "[Armour]", "values": [["84", 0]]}],
                    "extended": {"ar": 101},
                },
            }
        ],
        language="en",
    )
    stats = {entry["key"]: (entry["label"], entry["value"]) for entry in rows[0]["preview"]["stats"]}
    assert stats == {"ar": ("Armour", "101")}


def test_summarize_listings_translates_current_currency():
    rows = summarize_listings(
        [
            {
                "listing": {
                    "price": {"amount": 1, "currency": "regal"},
                    "account": {"name": "Bob"},
                },
                "item": {"ilvl": 60},
            },
            {
                "listing": {
                    "price": {"amount": 3, "currency": "exalted"},
                    "account": {"name": "Eve"},
                },
                "item": {"ilvl": 60},
            },
        ],
        language="ru",
    )
    assert [row["price"] for row in rows] == ["1 Сфера царей", "3 Сфера возвышения"]


def test_summarize_listings_keeps_fifteen_rows():
    listings = [
        {
            "listing": {
                "price": {"amount": index + 1, "currency": "exalted"},
                "indexed": "2026-12-22T10:15:00Z",
                "account": {"name": f"Seller{index}"},
            },
            "item": {"ilvl": 60 + index},
        }
        for index in range(25)
    ]
    rows = summarize_listings(listings)
    assert len(rows) == 15
    assert rows[-1]["seller"] == "Seller14"


def test_summarize_listings_translates_preview_mods_with_mod_stats():
    class FakeStats:
        def translate(self, text, from_language="en", to_language="ru"):
            if text == "+70 to maximum Life" and from_language == "en" and to_language == "ru":
                return "+70 к максимуму здоровья"
            return ""

    rows = summarize_listings(
        [
            {
                "listing": {
                    "price": {"amount": 1, "currency": "exalted"},
                    "indexed": "2026-12-22T10:15:00Z",
                    "account": {"name": "Seller"},
                },
                "item": {
                    "ilvl": 70,
                    "name": "Grim Loop",
                    "typeLine": "Gold Ring",
                    "rarity": "rare",
                    "explicitMods": [
                        "+70 to maximum Life",
                        "[ManaLeech|Leech] 6.53% of [Physical|Physical] Damage",
                    ],
                },
            }
        ],
        mod_stats=FakeStats(),
    )
    mods = [mod["text"] for mod in rows[0]["preview"]["mods"]]
    assert mods == ["+70 к максимуму здоровья", "Leech 6.53% of Physical Damage"]


def test_cache_translations_from_poe2db_translate_trade_mods():
    from pathlib import Path

    cache_dir = Path(__file__).resolve().parent.parent / "cache"
    if not (cache_dir / "mod_translations.json").exists():
        return
    stats = ModStats.from_file(cache_dir / "mod_stats.json")
    assert stats.translate("+17 to [Strength|Strength]", "en", "ru") == "+17 к силе"
    assert (
        stats.translate("Adds 11 to 16 [Fire|Fire] damage to [Attack|Attack]", "en", "ru")
        == "Добавляет от 11 до 16 урона от огня к атакам"
    )


def test_mod_stats_translate_poe2db_templates_strip_tags_and_plurals():
    stats = ModStats(
        translations={
            "templates": {
                "adds # to # fire damage to attacks": "Добавляет от # до # урона от огня к атакам",
                "leeches #% of physical damage as mana": "#% физического урона от атак похищается в виде маны",
            }
        }
    )
    assert (
        stats.translate("Adds 11 to 16 [Fire|Fire] damage to [Attack|Attack]", "en", "ru")
        == "Добавляет от 11 до 16 урона от огня к атакам"
    )
    assert (
        stats.translate(
            "[ManaLeech|Leech] 6.53% of [Physical|Physical] Damage as Mana", "en", "ru"
        )
        == "6.53% физического урона от атак похищается в виде маны"
    )


def test_mod_stats_translate_uses_ru_templates_and_numbers():
    stats = ModStats(
        {
            "stats": [
                {
                    "id": "life",
                    "better": 1,
                    "matchers": {
                        "en": ["# to maximum life"],
                        "ru": ["# к максимуму здоровья"],
                    },
                    "ids": {"explicit": "explicit.stat_1"},
                }
            ]
        }
    )
    assert stats.translate("+70 to maximum Life", "en", "ru") == "+70 к максимуму здоровья"
    assert stats.translate("Unknown Mod", "en", "ru") == ""
    assert stats.translate("70 к максимуму здоровья", "ru", "en") == "70 to maximum life"


def test_format_indexed_returns_relative_time():
    from datetime import datetime, timezone

    from pricelens.mod_menu import format_indexed

    now = datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc)
    assert format_indexed("2026-12-22T11:55:00Z", "ru", now=now) == "5 минут назад"
    assert format_indexed("2026-12-22T11:00:00Z", "ru", now=now) == "1 час назад"
    assert format_indexed("2026-12-22T09:00:00Z", "ru", now=now) == "3 часа назад"
    assert format_indexed("2026-12-20T12:00:00Z", "ru", now=now) == "2 дня назад"
    assert format_indexed("2026-12-22T11:59:30Z", "ru", now=now) == "только что"
    assert format_indexed("2026-12-22T11:55:00Z", "en", now=now) == "5 min ago"


class _FakeWindow:
    pass


def test_build_query_plans_level_filter_is_in_type_filters():
    item = parse_item_text(RARE_RU)
    plans = build_query_plans(
        item,
        MOD_STATS,
        BASE_TYPES,
        "ru",
        meta={"level": 77, "rarity": "rare", "corrupted": False},
    )
    assert plans
    filters = plans[0].query["filters"]
    assert filters["type_filters"]["filters"]["ilvl"] == {"min": 77}
    assert filters["type_filters"]["filters"]["rarity"]["option"] == "rare"
    assert filters["misc_filters"]["filters"]["corrupted"]["option"] == "false"
    assert "ilvl" not in filters["misc_filters"]["filters"]


def test_summarize_listings_includes_currency_for_icon():
    rows = summarize_listings(
        [
            {
                "listing": {"price": {"amount": 2, "currency": "divine"}, "account": {"name": "S"}},
                "item": {"ilvl": 80},
            }
        ]
    )
    assert rows[0]["currency"] == "divine"


def test_mod_menu_auto_search_triggers_initial_search_when_enabled():
    from pricelens import mod_menu

    class FakeWindow:
        def __init__(self):
            self.jobs = []

        def after(self, delay, callback):
            self.jobs.append((delay, callback))
            return "job"

        def after_cancel(self, job):
            pass

    menu = object.__new__(mod_menu.ModMenuWindow)
    menu._closed = False
    menu._auto_job = None
    menu.window = FakeWindow()
    started = []
    menu._start_search = lambda: started.append("search")
    menu._auto_search_on_open = True
    menu._on_search = lambda filters, meta: started.append("callback")
    # emulate the end of ModMenuWindow.__init__
    if menu._auto_search_on_open and menu._on_search is not None:
        menu._auto_search_on_open = False
        menu._schedule_auto_search(0)
    assert len(menu.window.jobs) == 1
    delay, callback = menu.window.jobs[0]
    assert delay == 0
    callback()
    assert started == ["search"]


def test_mod_menu_footer_is_not_drawn():
    from pricelens import mod_menu

    assert not hasattr(mod_menu.ModMenuWindow, "_draw_footer")
    menu = object.__new__(mod_menu.ModMenuWindow)
    menu.window = None
    # _render must not require footer helper
    menu._closed = True
    menu._render()


def test_search_button_opens_trade_url_only_when_result_ready():
    from pricelens import mod_menu

    menu = object.__new__(mod_menu.ModMenuWindow)
    menu._search_in_flight = False
    menu._result = ModPriceResult(
        total=1,
        search_url="https://www.pathofexile.com/trade2/search/poe2/Standard/abc",
    )
    opened = []
    menu._on_open_url = opened.append
    menu._open_result_search()
    assert opened == ["https://www.pathofexile.com/trade2/search/poe2/Standard/abc"]

    menu._result = None
    menu._open_result_search()
    assert len(opened) == 1

    menu._result = ModPriceResult(total=1, search_url="https://example.test/search")
    menu._search_in_flight = True
    assert menu._current_search_url() == ""
    menu._open_result_search()
    assert len(opened) == 1


def test_mod_menu_contains_point_includes_menu_and_listing(monkeypatch):
    from pricelens import mod_menu

    window = _FakeWindow()
    listing = _FakeWindow()
    listing.is_open = lambda: True
    listing.contains_screen_point = lambda x, y: 500 <= x < 600 and 0 <= y < 100
    monkeypatch.setattr(mod_menu, "_point_in_window", lambda w, x, y: 0 <= x < 100 and 0 <= y < 100)

    menu = object.__new__(mod_menu.ModMenuWindow)
    menu._closed = False
    menu._click_was_down = False
    menu.window = window
    menu._listing = listing
    menu.close = lambda: setattr(menu, "_closed", True)

    monkeypatch.setattr(mod_menu, "_left_button_pressed", lambda: False)
    menu._check_outside_click()
    assert menu._closed is False

    monkeypatch.setattr(mod_menu, "_left_button_pressed", lambda: True)
    monkeypatch.setattr(mod_menu, "_cursor_screen_pos", lambda: (50, 50))
    menu._check_outside_click()
    assert menu._closed is False

    menu._click_was_down = False
    monkeypatch.setattr(mod_menu, "_cursor_screen_pos", lambda: (550, 50))
    menu._check_outside_click()
    assert menu._closed is False

    menu._click_was_down = False
    monkeypatch.setattr(mod_menu, "_cursor_screen_pos", lambda: (300, 300))
    menu._check_outside_click()
    assert menu._closed is True


def test_toggling_mod_in_properties_window_schedules_search_instead_of_starting_immediately():
    from pricelens import mod_menu

    item = parse_item_text(DESECRATED_HYBRID_RU)
    options = build_mod_options(item, HYBRID_STATS, "ru")
    menu = object.__new__(mod_menu.ModMenuWindow)
    menu._options = options
    menu._language = "ru"
    menu._search_in_flight = False
    menu._closed = False
    menu._render = lambda: None
    calls = []
    menu._schedule_auto_search = lambda delay_ms=mod_menu.AUTO_SEARCH_DELAY_MS: calls.append("schedule")
    menu._start_search = lambda: calls.append("search")
    menu._make_toggle(options[0])()
    menu._toggle_stat(options[1], options[1].stats[0])
    assert calls == ["schedule", "schedule"]


def test_auto_search_debounce_cancels_previous_timer():
    from pricelens import mod_menu

    class FakeWindow:
        def __init__(self):
            self.jobs = {}
            self.counter = 0

        def after(self, delay, callback):
            self.counter += 1
            job = f"job{self.counter}"
            self.jobs[job] = (delay, callback)
            return job

        def after_cancel(self, job):
            self.jobs.pop(job, None)

    menu = object.__new__(mod_menu.ModMenuWindow)
    menu._closed = False
    menu._auto_job = None
    menu.window = FakeWindow()
    calls = []
    menu._start_search = lambda: calls.append("search")
    menu._schedule_auto_search()
    menu._schedule_auto_search()
    menu._schedule_auto_search()
    assert len(menu.window.jobs) == 1
    delay, callback = next(iter(menu.window.jobs.values()))
    assert delay == mod_menu.AUTO_SEARCH_DELAY_MS
    callback()
    assert calls == ["search"]


def test_search_started_while_in_flight_reruns_after_result():
    from pricelens import mod_menu

    menu = object.__new__(mod_menu.ModMenuWindow)
    menu._language = "ru"
    menu._result = None
    menu._search_in_flight = True
    menu._auto_pending = False
    menu._auto_job = None
    menu._closed = False
    menu._sync_listing = lambda **kwargs: None
    scheduled = []
    menu._schedule_auto_search = lambda delay_ms=mod_menu.AUTO_SEARCH_DELAY_MS: scheduled.append(delay_ms)
    menu._start_search()
    assert menu._auto_pending is True
    result = ModPriceResult(total=0)
    menu._error_text = lambda result: "Цена не найдена"
    menu._result_lines = lambda: ("", "")
    menu._apply_result(result)
    assert menu._auto_pending is False
    assert scheduled == [mod_menu.AUTO_SEARCH_RETRY_MS]


def test_apply_result_sends_only_matched_mods_without_price_to_listing_window():
    from pricelens import mod_menu

    menu = object.__new__(mod_menu.ModMenuWindow)
    menu._language = "ru"
    menu._result = None
    menu._search_in_flight = True
    menu._price_text_fn = lambda result: "3.5 div"
    menu._info_text_fn = lambda result: "Лотов: 4 · Модов: 1/2"
    menu._error_text = lambda result: "Цена не найдена"
    received = []
    menu._sync_listing = lambda **kwargs: received.append(kwargs)
    result = ModPriceResult(total=4, price_div=3.5, matched_mods=1, total_mods=2, plan="all_mods")
    menu._apply_result(result)
    assert received == [
        {
            "rows": [],
            "status": "",
            "searching": False,
            "info_line": "Лотов: 4 · Модов: 1/2",
        }
    ]


def test_apply_result_partial_keeps_searching_and_updates_rows():
    from pricelens import mod_menu

    menu = object.__new__(mod_menu.ModMenuWindow)
    menu._language = "ru"
    menu._result = None
    menu._search_in_flight = True
    menu._auto_pending = False
    menu._price_text_fn = lambda result: "3.5 div"
    menu._info_text_fn = lambda result: "Лотов: 7 · Модов: 2/2"
    menu._error_text = lambda result: "Цена не найдена"
    received = []
    menu._sync_listing = lambda **kwargs: received.append(kwargs)
    rows = [{"price": "2 div", "currency": "divine", "ilvl": 84, "indexed": "", "seller": "seller"}]
    result = ModPriceResult(total=7, partial=True, listings=rows, search_url="https://example.test/q")
    menu._apply_result(result)
    assert menu._search_in_flight is True
    assert menu._current_search_url() == "https://example.test/q"
    assert received == [
        {
            "rows": rows,
            "status": "",
            "searching": True,
            "info_line": "Лотов: 7 · Модов: 2/2",
        }
    ]


def test_mod_menu_trial_rows_replace_mods_list_and_layout_height():
    from pricelens import mod_menu
    from pricelens.trial_uniques import TRIAL_CHAOS, TRIAL_SEKHEMAS, trial_rows

    menu = object.__new__(mod_menu.ModMenuWindow)
    menu._is_trial = True
    menu._trial_rows = trial_rows(TRIAL_CHAOS, None, "ru")
    entries = menu._trial_layout_geometry()
    assert len(entries) == 6
    assert entries[0][2] == "Уникальные предметы"
    assert entries[0][3] is None
    assert menu._layout_height() == mod_menu.TRIAL_GROUP_H + 5 * mod_menu.TRIAL_ROW_H

    menu._trial_rows = trial_rows(TRIAL_SEKHEMAS, None, "ru")
    entries = menu._trial_layout_geometry()
    groups = [entry[2] for entry in entries if entry[3] is None]
    assert groups == ["Уникальные предметы", "Уникальные реликвии"]
    assert menu._layout_height() == 2 * mod_menu.TRIAL_GROUP_H + 14 * mod_menu.TRIAL_ROW_H


def test_mod_menu_apply_trial_rows_updates_prices_and_scroll():
    from pricelens import mod_menu
    from pricelens.trial_uniques import TRIAL_CHAOS, trial_rows

    snapshot = {"items": {"g": {"name_en": "Glimpse of Chaos", "base_type": "Tribal Mask", "price_div": 0.5}}}
    menu = object.__new__(mod_menu.ModMenuWindow)
    menu._closed = False
    menu._trial_rows = []
    menu._is_trial = False
    menu._trial_status = ""
    menu._trial_searching = True
    menu._scroll = 10.0
    menu._scroll_max = 0.0
    menu._rows_area_h = 100.0
    rendered = []
    menu._render = lambda: rendered.append(True)
    rows = trial_rows(TRIAL_CHAOS, snapshot, "ru", lambda value: f"{value} div")
    menu._apply_trial_rows(rows, status="", searching=False)
    assert menu._is_trial is True
    assert [row["price"] for row in menu._trial_rows] == ["0.5 div", "", "", "", ""]
    assert menu._trial_searching is False
    assert menu._scroll_max == menu._layout_height() - 100.0
    assert menu._scroll == min(10.0, menu._scroll_max)
    assert rendered


def test_mod_menu_draw_trial_rows_puts_price_next_to_each_item():
    from pricelens import mod_menu
    from pricelens.trial_uniques import TRIAL_CHAOS, trial_rows

    menu = object.__new__(mod_menu.ModMenuWindow)
    menu._language = "ru"
    menu._scale = 1.0
    menu._fonts = {}
    menu._p = lambda value: max(1, int(round(value)))
    menu._rows_top = 138.0
    menu._rows_area_h = 500.0
    menu._scroll = 0.0
    menu._scroll_max = 0.0
    menu._is_trial = True
    menu._trial_searching = False
    menu._trial_rows = trial_rows(TRIAL_CHAOS, None, "ru", lambda value: f"{value} div")
    calls = []
    menu._text = lambda x, y, text, family, size, fill, anchor="nw", weight="normal", width=None: calls.append(
        (x, anchor, str(text))
    )
    menu._poly = lambda *a, **k: None
    menu._line = lambda *a, **k: None
    menu._fit_width = lambda text, max_w, size=15.5, weight="bold": str(text)
    menu._draw_trial_rows()
    names = [text for x, anchor, text in calls if x == mod_menu.TRIAL_NAME_X]
    prices = [text for x, anchor, text in calls if x == mod_menu.TRIAL_PRICE_RIGHT]
    assert names == [
        "Взгляд хаоса",
        "Кузня ненависти",
        "Махинации Махушотля",
        "Былой блеск",
        "Зарождение Зерфи",
    ]
    assert len(prices) == 5
    assert all(anchor == "e" for x, anchor, text in calls if x == mod_menu.TRIAL_PRICE_RIGHT)


def test_meta_payload_includes_base_toggle():
    from pricelens import mod_menu

    menu = object.__new__(mod_menu.ModMenuWindow)
    menu._meta = {"level": "77", "rarity": "rare", "corrupted": False, "base": True}
    menu._dps_vars = {}
    payload = menu.meta_payload()
    assert payload["base"] is True
    assert payload["level"] == 77

    menu._render = lambda: None
    menu._schedule_auto_search = lambda: None
    menu._toggle_base()
    assert menu._meta["base"] is False
    assert menu.meta_payload()["base"] is False


def test_meta_payload_base_search_disabled_by_default():
    from pricelens import mod_menu

    menu = object.__new__(mod_menu.ModMenuWindow)
    menu._meta = {"level": "", "rarity": "rare", "corrupted": False}
    menu._dps_vars = {}
    assert menu.meta_payload()["base"] is False

    menu._render = lambda: None
    menu._schedule_auto_search = lambda: None
    menu._toggle_base()
    assert menu._meta["base"] is True


def test_meta_payload_includes_unidentified_toggle():
    from pricelens import mod_menu

    menu = object.__new__(mod_menu.ModMenuWindow)
    menu._meta = {"level": "77", "rarity": "rare", "corrupted": False, "base": False}
    menu._dps_vars = {}
    assert menu.meta_payload()["unidentified"] is False
    menu._render = lambda: None
    menu._schedule_auto_search = lambda: None
    menu._toggle_unidentified()
    assert menu._meta["unidentified"] is True
    assert menu.meta_payload()["unidentified"] is True
    menu._toggle_unidentified()
    assert menu._meta["unidentified"] is False
    assert menu.meta_payload()["unidentified"] is False


def test_currency_mod_menu_keeps_currency_rarity_and_forces_base():
    from pricelens import mod_menu

    menu = object.__new__(mod_menu.ModMenuWindow)
    menu._language = "ru"
    menu._meta = {"level": "81", "rarity": "currency", "corrupted": False, "base": False}
    menu._dps_vars = {}
    assert menu._rarity_label() == "Валюта"
    payload = menu.meta_payload()
    assert payload["rarity"] == "currency"
    assert payload["base"] is True

    menu._render = lambda: None
    menu._schedule_auto_search = lambda: None
    menu._toggle_base()
    assert menu._meta["base"] is False
    assert menu.meta_payload()["base"] is True

    menu._set_rarity("rare")
    assert menu._meta["rarity"] == "currency"
    menu._cycle_rarity()
    assert menu._meta["rarity"] == "currency"


def test_tablet_mod_menu_forces_base_and_hides_base_toggle():
    from pricelens import mod_menu

    menu = object.__new__(mod_menu.ModMenuWindow)
    menu._is_tablet = True
    menu._meta = {"level": "", "rarity": "rare", "corrupted": False, "base": False}
    menu._dps_vars = {}
    assert menu.meta_payload()["base"] is True
    menu._meta["base"] = False
    menu._render = lambda: None
    menu._schedule_auto_search = lambda: None
    menu._toggle_base()
    assert menu._meta["base"] is False
    assert menu.meta_payload()["base"] is True
    # Уровень предмета у плиток скрыт и в запрос не попадает, даже если он есть в _meta.
    menu._meta["level"] = "82"
    assert menu.meta_payload()["level"] is None


def test_meta_payload_includes_sockets_filter():
    from pricelens import mod_menu

    menu = object.__new__(mod_menu.ModMenuWindow)
    menu._meta = {"level": "", "rarity": "rare", "corrupted": False, "sockets": "2"}
    menu._dps_vars = {}
    assert menu.meta_payload()["sockets"] == 2

    for invalid in ("", "abc", "-1"):
        menu._meta["sockets"] = invalid
        assert "sockets" not in menu.meta_payload()


def test_draw_meta_places_sockets_entry_next_to_base_toggle():
    from pricelens import mod_menu

    menu = object.__new__(mod_menu.ModMenuWindow)
    menu._meta = {
        "level": "80",
        "rarity": "rare",
        "corrupted": False,
        "base": False,
        "unidentified": False,
        "sockets": "",
    }
    menu._language = "ru"
    menu._is_tablet = False
    menu._is_currency = False
    menu._has_weapon = False
    menu._is_trial = False
    menu._level_var = object()
    menu._sockets_var = object()
    menu._rarity_label = lambda: "Редкий"
    texts = []
    entries = []
    toggles = []
    menu._text = lambda x, y, text, *a, **k: texts.append((x, text))
    menu._poly = lambda *a, **k: None
    menu._line = lambda *a, **k: None
    menu._region = lambda *a, **k: None
    menu._make_meta_entry = lambda x, y, var, **k: entries.append((x, var))
    menu._draw_meta_toggle = lambda label, lx, ly, x, y, w, h, on, cb, ru: toggles.append((label, lx, x, w))
    menu._draw_meta()

    positions = menu._meta_positions()
    assert set(positions) == {"level", "rarity", "corrupted", "base", "sockets", "unidentified"}
    assert [entry for entry in entries] == [
        (positions["level"][0], menu._level_var),
        (positions["sockets"][0], menu._sockets_var),
    ]
    assert (positions["sockets"][2], "Гнёзда") in texts
    base_toggle = next(item for item in toggles if item[0] == "База")
    unidentified_toggle = next(item for item in toggles if item[0] == "Неопознан")
    sockets_center = positions["sockets"][2]
    assert base_toggle[1] < sockets_center < unidentified_toggle[1]
    ordered = sorted(positions.values())
    assert ordered[0][0] >= 14.0
    assert ordered[-1][0] + ordered[-1][1] <= mod_menu.MODS_COL_W - 14.0 + 0.01
    for (x, width, _cx), (next_x, _next_w, _next_cx) in zip(ordered, ordered[1:]):
        assert x + width < next_x

    # У плиток скрыты уровень предмета, переключатель «База» и фильтр гнёзд.
    menu._is_tablet = True
    texts.clear()
    entries.clear()
    toggles.clear()
    menu._draw_meta()
    assert not any("Гнёзда" == text for _x, text in texts)
    assert not any("Уровень" == text for _x, text in texts)
    assert entries == []
    assert {label for label, *_rest in toggles} == {"Осквернён", "Неопознан"}
    assert set(menu._meta_positions()) == {"rarity", "corrupted", "unidentified"}


def test_mod_menu_title_includes_category_and_keeps_base_name():
    from pricelens.mod_menu import mod_menu_title

    item = parse_item_text(
        "Класс предмета: Перчатки\nРедкость: Редкий\nУнылый хват\nИзысканные перчатки\n"
    )
    assert item is not None
    assert mod_menu_title(item) == "Перчатки · Изысканные перчатки"

    unique = parse_item_text(
        "Класс предмета: Перчатки\nРедкость: Уникальный\nУнылый хват\nИзысканные перчатки\n"
    )
    assert mod_menu_title(unique) == "Перчатки · Унылый хват"

    no_class = parse_item_text("Редкость: Редкий\nУнылый хват\nИзысканные перчатки\n")
    assert mod_menu_title(no_class) == "Изысканные перчатки"


def test_initial_dps_text_reduces_by_ten_percent_rounded_up():
    from pricelens.mod_menu import initial_dps_text

    assert initial_dps_text(161.4) == "145.3"
    assert initial_dps_text(58.2) == "52.4"
    assert initial_dps_text(103.2) == "92.9"
    assert initial_dps_text(100) == "90.0"
    assert initial_dps_text("bad") == ""
    assert initial_dps_text(None) == ""


def test_weapon_attack_speed_uses_local_stat_id():
    stats = ModStats(
        {
            "text_ids": {
                "ru": {"#% повышение скорости атаки": {"explicit": "explicit.stat_global"}}
            },
            "weapon_text_ids": {
                "ru": {"#% повышение скорости атаки": {"explicit": "explicit.stat_local"}}
            },
            "stats": [],
        }
    )
    assert (
        stats.match("13% повышение скорости атаки", "ru", "explicit", weapon=True).stat_id
        == "explicit.stat_local"
    )
    assert (
        stats.match("13% повышение скорости атаки", "ru", "explicit", weapon=False).stat_id
        == "explicit.stat_global"
    )


def test_build_mod_options_weapon_attack_speed_uses_local_stat():
    from pathlib import Path

    cache = Path(__file__).resolve().parent.parent / "cache" / "mod_stats.json"
    if not cache.exists():
        return
    text = """Класс предмета: Одноручные мечи
Редкость: Уникальный
Зелёный бивень
Алтарный меч
--------
Физический урон: 22-36
Атак в секунду: 1.64
--------
Уровень предмета: 80
--------
13% повышение скорости атаки
"""
    item = parse_item_text(text)
    assert item is not None and item.is_weapon is True
    options = build_mod_options(item, ModStats.from_file(cache), "ru")
    assert [option.stat_id for option in options] == ["explicit.stat_210067635"]


def test_mod_menu_partitions_options_into_prefix_suffix_and_other_columns():
    from pricelens import mod_menu

    def option(text, affix="", kind="explicit", matched=True):
        return mod_menu.ModOption(
            stats=[mod_menu.ModStat(text=text, matched=matched, selected=matched)],
            affix=affix,
            kind=kind,
        )

    menu = object.__new__(mod_menu.ModMenuWindow)
    menu._language = "ru"
    menu._options = [
        option("prefix", affix="prefix"),
        option("suffix", affix="suffix"),
        option("implicit", kind="implicit"),
        option("enchant", kind="enchant"),
        option("fractured prefix", affix="prefix", kind="fractured"),
        option("unmatched suffix", affix="suffix", matched=False),
    ]
    parts = menu._partition_options()
    assert [i for i, _o in parts["prefix"]] == [0, 4]
    assert [i for i, _o in parts["suffix"]] == [1, 5]
    assert [i for i, _o in parts["other"]] == [2, 3]

    _, prefix_h = menu._rows_for_items(parts["prefix"])
    _, suffix_h = menu._rows_for_items(parts["suffix"])
    assert menu._layout_height() == max(prefix_h, suffix_h)


def test_mod_menu_row_metrics_fit_fields_inside_affix_column():
    from pricelens import mod_menu

    for width in (mod_menu.AFFIX_COL_W, mod_menu.OTHER_COL_W):
        metrics = mod_menu.ModMenuWindow._row_metrics(width)
        assert metrics["text_x"] == 31.0
        assert metrics["text_w"] > 200.0
        assert metrics["text_x"] + metrics["text_w"] < metrics["min_x"]
        assert metrics["min_x"] + mod_menu.FIELD_W < metrics["max_x"]
        assert metrics["max_x"] + mod_menu.FIELD_W < metrics["frac_cx"]
        assert metrics["frac_cx"] + mod_menu.ROW_FRACT_W / 2.0 <= width - mod_menu.ROW_PAD_X + 0.01


def test_mod_menu_compute_layout_stacks_properties_above_listings():
    from pricelens import mod_menu

    def option(text, affix="", kind="explicit"):
        return mod_menu.ModOption(
            stats=[mod_menu.ModStat(text=text, matched=True, selected=True)],
            affix=affix,
            kind=kind,
        )

    menu = object.__new__(mod_menu.ModMenuWindow)
    menu._is_trial = False
    menu._weapon_h = 0.0
    menu._language = "ru"
    menu._options = [
        option("префикс", affix="prefix"),
        option("суффикс", affix="suffix"),
        option("неявный", kind="implicit"),
    ]
    menu._compute_layout(2000.0)
    assert menu._other_head_top is not None
    assert menu._other_content_h > 0
    assert menu._columns_top == (
        mod_menu.HEADER_H
        + mod_menu.META_H
        + mod_menu.OTHER_TOP_GAP
        + mod_menu.OTHER_HEAD_H
        + menu._other_content_h
        + mod_menu.OTHER_GAP
    )
    assert menu._rows_top == menu._columns_top + mod_menu.COL_HEAD_H + mod_menu.COL_TABLE_HEAD_H
    assert menu._rows_area_h == max(menu._layout_height(), 80.0)
    assert menu._scroll_max == 0.0
    assert menu._bottom_top == menu._rows_top + menu._rows_area_h + mod_menu.MODS_FOOTER_H
    assert menu._h_logical == menu._bottom_top + menu._bottom_h
    assert menu._listing_rows_visible == mod_menu.STACKED_LISTING_ROWS
