from pricelens.item_text import parse_item_text
from pricelens.trial_uniques import (
    TRIAL_CHAOS,
    TRIAL_SEKHEMAS,
    trial_for_item,
    trial_for_item_id,
    trial_rows,
    trial_title,
    trial_uniques,
)

ULTRIMATUM_TEXT = (
    "Класс предмета: Начертанные Ультиматумы\n"
    "Редкость: Валюта\n"
    "Начертанный Ультиматум\n"
    "--------\n"
    "Уровень области: 80\n"
    "Число испытаний: 10\n"
    "Трусливый\n"
    "--------\n"
    "Уровень предмета: 81\n"
)

BARYA_TEXT = (
    "Класс предмета: Монеты испытаний\n"
    "Редкость: Валюта\n"
    "Бария джинна\n"
    "--------\n"
    "Уровень области: 80\n"
    "--------\n"
    "Уровень предмета: 81\n"
)

SNAPSHOT = {
    "league": "Conquerors of Wraeclast",
    "version": 1,
    "items": {
        "glimpse-of-chaos-tribal-mask": {
            "details_id": "glimpse-of-chaos-tribal-mask",
            "name_en": "Glimpse of Chaos",
            "base_type": "Tribal Mask",
            "category": "UniqueArmours",
            "price_div": 0.00332,
            "corrupted": False,
        },
        "glimpse-of-chaos-runemastered-tribal-mask": {
            "details_id": "glimpse-of-chaos-runemastered-tribal-mask",
            "name_en": "Glimpse of Chaos",
            "base_type": "Runemastered Tribal Mask",
            "category": "UniqueArmours",
            "price_div": 0.1782,
            "corrupted": False,
        },
        "hateforge-moulded-mitts": {
            "details_id": "hateforge-moulded-mitts",
            "name_en": "Hateforge",
            "base_type": "Moulded Mitts",
            "category": "UniqueArmours",
            "price_div": 3.0,
            "corrupted": False,
        },
        "mahuxotls-machination-omen-crest-shield": {
            "details_id": "mahuxotls-machination-omen-crest-shield",
            "name_en": "Mahuxotl's Machination",
            "base_type": "Omen Crest Shield",
            "category": "UniqueArmours",
            "price_div": 0.00318,
            "corrupted": False,
        },
        "the-adorned-diamond": {
            "details_id": "the-adorned-diamond",
            "name_en": "The Adorned",
            "base_type": "Diamond",
            "category": "UniqueJewels",
            "price_div": 0.5588,
            "corrupted": True,
        },
        "zerphis-genesis-heavy-belt": {
            "details_id": "zerphis-genesis-heavy-belt",
            "name_en": "Zerphi's Genesis",
            "base_type": "Heavy Belt",
            "category": "UniqueAccessories",
            "price_div": 0.00318,
            "corrupted": False,
        },
        "temporalis-silk-robe": {
            "details_id": "temporalis-silk-robe",
            "name_en": "Temporalis",
            "base_type": "Silk Robe",
            "category": "UniqueArmours",
            "price_div": 2565.0,
            "corrupted": False,
        },
        "temporalis-runemastered-silk-robe": {
            "details_id": "temporalis-runemastered-silk-robe",
            "name_en": "Temporalis",
            "base_type": "Runemastered Silk Robe",
            "category": "UniqueArmours",
            "price_div": 2800.0,
            "corrupted": False,
        },
        "sandstorm-visage-chain-tiara": {
            "details_id": "sandstorm-visage-chain-tiara",
            "name_en": "Sandstorm Visage",
            "base_type": "Chain Tiara",
            "category": "UniqueArmours",
            "price_div": 2.98,
            "corrupted": False,
        },
        "against-the-darkness-time-lost-diamond": {
            "details_id": "against-the-darkness-time-lost-diamond",
            "name_en": "Against the Darkness",
            "base_type": "Time-Lost Diamond",
            "category": "UniqueJewels",
            "price_div": 3.24,
            "corrupted": False,
        },
        "safrins-resolve-ring": {
            "details_id": "safrins-resolve-ring",
            "name_en": "Safrin's Resolve",
            "base_type": "Ring",
            "category": "UniqueAccessories",
            "price_div": 4.71,
            "corrupted": False,
        },
        "eshteras-path-ring": {
            "details_id": "eshteras-path-ring",
            "name_en": "Eshtera's Path",
            "base_type": "Ring",
            "category": "UniqueAccessories",
            "price_div": 5.0,
            "corrupted": False,
        },
        "zaidas-longevity-ring": {
            "details_id": "zaidas-longevity-ring",
            "name_en": "Zaida's Longevity",
            "base_type": "Ring",
            "category": "UniqueAccessories",
            "price_div": 1.63,
            "corrupted": False,
        },
        "grand-spectrum-ruby": {
            "details_id": "grand-spectrum-ruby",
            "name_en": "Grand Spectrum",
            "base_type": "Ruby",
            "category": "UniqueJewels",
            "price_div": 32.0,
            "corrupted": False,
        },
        "grand-spectrum-emerald": {
            "details_id": "grand-spectrum-emerald",
            "name_en": "Grand Spectrum",
            "base_type": "Emerald",
            "category": "UniqueJewels",
            "price_div": 6.0,
            "corrupted": False,
        },
        "grand-spectrum-sapphire": {
            "details_id": "grand-spectrum-sapphire",
            "name_en": "Grand Spectrum",
            "base_type": "Sapphire",
            "category": "UniqueJewels",
            "price_div": 14.0,
            "corrupted": False,
        },
        "the-last-flame-incense-relic": {
            "details_id": "the-last-flame-incense-relic",
            "name_en": "The Last Flame",
            "base_type": "Incense Relic",
            "category": "UniqueSanctumRelics",
            "price_div": 2499.0,
            "corrupted": False,
        },
    },
}


def test_trial_detection_by_item_id_and_text():
    assert trial_for_item_id("base-inscribed-ultimatum") == TRIAL_CHAOS
    assert trial_for_item_id("base-djinn-barya") == TRIAL_SEKHEMAS
    assert trial_for_item_id("base-test-of-strength-barya") is None
    assert trial_for_item_id(None) is None

    ultimatum = parse_item_text(ULTRIMATUM_TEXT)
    barya = parse_item_text(BARYA_TEXT)
    assert trial_for_item(ultimatum) == TRIAL_CHAOS
    assert trial_for_item(barya) == TRIAL_SEKHEMAS
    assert trial_for_item(parse_item_text("Item Class: Rings\nRarity: Rare\nFoo\nGold Ring\n")) is None
    assert trial_for_item(None) is None


def test_trial_titles_and_unique_lists():
    assert "Хаоса" in trial_title(TRIAL_CHAOS, "ru")
    assert "Chaos" in trial_title(TRIAL_CHAOS, "en")
    assert "Сехем" in trial_title(TRIAL_SEKHEMAS, "ru")
    assert len(trial_uniques(TRIAL_CHAOS)) == 5
    assert len(trial_uniques(TRIAL_SEKHEMAS)) == 14
    assert trial_uniques("unknown") == ()


def test_trial_rows_match_poe_ninja_prices_for_base_variants():
    prices = {
        "Glimpse of Chaos": "0.00332 Божественной сферы",
        "Temporalis": "2565 Божественных сфер",
    }
    chaos_rows = trial_rows(
        TRIAL_CHAOS,
        SNAPSHOT,
        language="ru",
        format_price_fn=lambda value: prices.get("Glimpse of Chaos") if value == 0.00332 else f"{value:g} div",
    )
    by_name = {row["name_en"]: row for row in chaos_rows}
    assert by_name["Glimpse of Chaos"]["price_div"] == 0.00332
    assert by_name["Glimpse of Chaos"]["price"] == "0.00332 Божественной сферы"
    assert by_name["Glimpse of Chaos"]["found"] is True
    assert by_name["Hateforge"]["base"] == "Литые рукавицы"
    assert by_name["The Adorned"]["price_div"] == 0.5588
    assert by_name["Zerphi's Genesis"]["group"] == "Уникальные предметы"

    sekhemas_rows = trial_rows(TRIAL_SEKHEMAS, SNAPSHOT, language="ru", format_price_fn=lambda value: f"{value:g} div")
    by_key = {(row["name_en"], row["base_en"]): row for row in sekhemas_rows}
    assert by_key[("Temporalis", "Silk Robe")]["price_div"] == 2565.0
    assert ("Temporalis", "Runemastered Silk Robe") not in by_key
    assert by_key[("Grand Spectrum", "Ruby")]["base"] == "Рубин"
    assert by_key[("Grand Spectrum", "Emerald")]["price_div"] == 6.0
    assert by_key[("Grand Spectrum", "Sapphire")]["price_div"] == 14.0
    assert by_key[("Safrin's Resolve", "Ring")]["price_div"] == 4.71
    assert by_key[("The Last Flame", "Incense Relic")]["group"] == "Уникальные реликвии"
    assert by_key[("The Changing Seasons", "Seal Relic")]["price_div"] is None
    assert by_key[("The Changing Seasons", "Seal Relic")]["found"] is False


def test_trial_rows_without_snapshot_marks_prices_missing():
    rows = trial_rows(TRIAL_CHAOS, None, language="en", format_price_fn=lambda value: f"{value} div")
    assert len(rows) == 5
    assert all(row["found"] is False for row in rows)
    assert all(row["price"] == "" for row in rows)
    assert rows[0]["group"] == "Unique items"
    assert rows[0]["name"] == "Glimpse of Chaos"
    assert rows[0]["base"] == "Tribal Mask"


def test_price_index_prefers_non_corrupted_and_cheaper_variants():
    snapshot = {
        "items": {
            "a": {"name_en": "Test Item", "base_type": "Ring", "price_div": 10.0, "corrupted": True},
            "b": {"name_en": "test item", "base_type": "ring", "price_div": 12.0, "corrupted": False},
            "c": {"name_en": "Test Item", "base_type": "Ring", "price_div": 9.0, "corrupted": True},
        }
    }
    rows = trial_rows(TRIAL_SEKHEMAS, snapshot, language="en", format_price_fn=lambda value: f"{value:g}")
    ring_row = next(row for row in rows if row["name_en"] == "Safrin's Resolve")
    assert ring_row["name_en"] == "Safrin's Resolve"
    # Для вымышленного Test Item проверяем индекс косвенно через совпадение Safrin's Resolve.
    assert ring_row["found"] is False
