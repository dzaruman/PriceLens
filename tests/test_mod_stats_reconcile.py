from pricelens.mod_stats import ModStats


def test_reconcile_stat_entries_remaps_and_drops_stale_ids():
    from tools.build_mod_stats import reconcile_stat_entries

    stats = [
        {
            "id": "culling_strike_threshold_+%",
            "matchers": {"en": ["#% increased culling strike threshold"]},
            "ids": {"explicit": "explicit.stat_old", "fractured": "fractured.stat_keep"},
        },
        {
            "id": "removed_mod",
            "matchers": {"en": ["removed mod text"]},
            "ids": {"explicit": "explicit.stat_gone"},
        },
    ]
    live = {
        "explicit.stat_new": "#% increased Culling Strike Threshold",
        "fractured.stat_keep": "#% increased Culling Strike Threshold",
    }
    result, report = reconcile_stat_entries(stats, live)
    assert result[0]["ids"] == {
        "explicit": "explicit.stat_new",
        "fractured": "fractured.stat_keep",
    }
    assert report["kept"] == 1
    assert report["remapped"] == [("explicit.stat_old", "explicit.stat_new")]
    assert report["dropped"] == ["explicit.stat_gone"]
    assert result[1]["ids"] == {}


def test_merge_live_trade2_stats_adds_missing_texts_and_ru_matchers():
    from tools.build_mod_stats import merge_live_trade2_stats

    stats = [
        {
            "id": "map_breach_monster_quantity_+%",
            "matchers": {
                "en": ["breaches in map have #% increased monster density"],
                "ru": ["#% увеличение плотности монстров в разломах на карте"],
            },
            "ids": {"explicit": "explicit.stat_1210760818"},
        }
    ]
    live = {
        "explicit.stat_1210760818": "Breaches in Map have #% increased Pack Size",
        "explicit.stat_3762913035": (
            "Unstable Breaches in Map spawn an additional Rare Monster when Stabilised"
        ),
    }
    result, report = merge_live_trade2_stats(stats, live)
    assert report["added"] == ["explicit.stat_1210760818", "explicit.stat_3762913035"]
    density = result[0]
    assert density["matchers"]["en"] == ["breaches in map have #% increased monster density"]
    pack_size = result[1]
    assert pack_size["matchers"]["en"] == ["breaches in map have #% increased pack size"]
    assert "#% увеличение размера групп монстров в разломах на карте" in pack_size["matchers"]["ru"]
    assert pack_size["ids"] == {"explicit": "explicit.stat_1210760818"}
    unstable = result[2]
    assert unstable["ids"] == {"explicit": "explicit.stat_3762913035"}
    assert unstable["matchers"]["en"] == [
        "unstable breaches in map spawn an additional rare monster when stabilised",
        "unstable breaches in map spawn # additional rare monsters when stabilised",
    ]
    assert "нестабильные разломы на карте порождают дополнительного редкого монстра при стабилизации" in unstable["matchers"]["ru"]

    parsed = ModStats({"stats": result})
    match = parsed.lookup(
        "Нестабильные Разломы на карте порождают дополнительного редкого монстра при стабилизации",
        "ru",
    )
    assert [m.stat_id for m in match] == ["explicit.stat_3762913035"]
    match = parsed.lookup("6% увеличение размера групп монстров в Разломах на карте", "ru")
    assert [m.stat_id for m in match] == ["explicit.stat_1210760818"]


def test_merge_live_trade2_stats_adds_tablet_mods_and_variants():
    from tools.build_mod_stats import (
        LIVE_STAT_RU_MATCHERS,
        append_extra_stat_variants,
        merge_live_trade2_stats,
    )

    live = {
        "explicit.stat_4142653832": "Map has #% increased Monster Rarity",
        "explicit.stat_1210760818": "Breaches in Map have #% increased Pack Size",
        "implicit.stat_3035440454": "Adds Vaal Beacons to a Map \n# use remaining",
    }
    stats, report = merge_live_trade2_stats([], live)
    assert set(report["added"]) == set(live)
    keys = [key for entry in stats for key in entry["matchers"]["en"]]
    assert "map has #% increased monster rarity" in keys
    assert "adds vaal beacons to a map # use remaining" in keys
    assert "adds vaal beacons to a map # uses remaining" in keys
    assert "breaches in map have #% increased pack size" in LIVE_STAT_RU_MATCHERS
    stats, extra = append_extra_stat_variants(stats, live)
    en_keys = [key for entry in stats for key in entry["matchers"]["en"]]
    assert "breaches in map have #% reduced pack size" in en_keys
    reduced = [e for e in stats if "breaches in map have #% reduced pack size" in e["matchers"]["en"]]
    assert reduced and reduced[0]["ids"] == {"explicit": "explicit.stat_1210760818"}
    assert "#% уменьшение размера групп монстров в разломах на карте" in reduced[0]["matchers"]["ru"]
    parsed = ModStats({"stats": stats})
    assert [m.stat_id for m in parsed.lookup("20% увеличение редкости монстров на карте", "ru")] == [
        "explicit.stat_4142653832"
    ]
    assert [m.stat_id for m in parsed.lookup("10% уменьшение размера групп монстров в Разломах на карте", "ru")] == [
        "explicit.stat_1210760818"
    ]
    assert [m.stat_id for m in parsed.lookup("Добавляет маяки ваал на карту\nОсталось зарядов - 10", "ru")] == [
        "implicit.stat_3035440454"
    ]


def test_merge_affinity_stats_adds_affinities_and_unique_templates():
    from tools.build_mod_stats import merge_affinity_stats

    live = {
        "explicit.stat_1867001943|7": "Grants Lesser Vitae Affinity",
        "explicit.stat_3850797892|47": "Grants Moderate Siege Affinity",
        "explicit.stat_2541588780|1": "Grants Greater Molten Affinity",
        "explicit.stat_123": "+10 to Strength",
    }
    stats, report = merge_affinity_stats([], live)
    assert len(report["added"]) == 6  # 3 аффинитета + 3 шаблона алмаза
    parsed = ModStats({"stats": stats})
    ru = parsed.match("Дарует Lesser Vitae Affinity", "ru", "explicit")
    assert ru is not None and ru.stat_id == "explicit.stat_1867001943|7"
    en = parsed.match("Grants Moderate Siege Affinity", "en", "explicit")
    assert en is not None and en.stat_id == "explicit.stat_3850797892|47"
    lookup = parsed.lookup("Grants Greater Molten Affinity", "en")
    assert [m.stat_id for m in lookup] == ["explicit.stat_2541588780|1"]
    assert parsed.translate("Grants a random Lesser Affinity", "en", "ru") == "Дарует случайное lesser affinity"
    assert [m.stat_id for m in parsed.lookup("+10 to Strength", "en")] == []


def test_cache_mod_stats_has_pale_sovereigns_demand_affinities():
    from pathlib import Path

    from pricelens.mod_stats import ModStats

    cache = Path(__file__).resolve().parent.parent / "cache" / "mod_stats.json"
    parsed = ModStats.from_file(cache)
    match = parsed.match("Дарует Lesser Vitae Affinity", "ru", "explicit")
    assert match is not None and match.stat_id == "explicit.stat_1867001943|7"
    match = parsed.match("Grants Moderate Siege Affinity", "en", "explicit")
    assert match is not None and match.stat_id == "explicit.stat_3850797892|47"
    assert parsed.match("Дарует случайное Lesser Affinity", "ru") is None  # шаблон без фильтра
    assert parsed.translate("Grants a random Lesser Affinity", "en", "ru") == "Дарует случайное lesser affinity"


def test_mod_stats_entry_without_ids_still_translates():
    stats = ModStats(
        {
            "stats": [
                {
                    "id": "no_longer_in_trade2",
                    "matchers": {
                        "en": ["# to maximum life"],
                        "ru": ["# к максимуму здоровья"],
                    },
                    "ids": {},
                }
            ]
        }
    )
    assert stats.lookup("+70 to maximum life", "en") == []
    assert stats.translate("+70 to maximum life", "en", "ru") == "+70 к максимуму здоровья"
