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
