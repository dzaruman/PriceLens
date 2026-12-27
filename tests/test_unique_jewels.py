from pathlib import Path

from pricelens.item_text import parse_item_text
from pricelens.mod_stats import BaseTypes, ModStats
from pricelens.trade_query import build_query_plans, resolve_names

CACHE = Path(__file__).resolve().parent.parent / "cache"

DIAMOND_RU = """Класс предмета: Самоцветы
Редкость: Редкий
Мерцающий алмаз
Алмаз
--------
Уровень предмета: 80
--------
"""

NORMAL_DIAMOND_RU = """Класс предмета: Самоцветы
Редкость: Обычный
Алмаз
--------
"""

UNIQUE_DIAMOND_RU = """Класс предмета: Самоцветы
Редкость: Уникальный
Управляемый метаморфоз
Алмаз
--------
"""

RUBY_RU = """Класс предмета: Самоцветы
Редкость: Обычный
Рубин
"""

SAPPHIRE_RU = """Класс предмета: Самоцветы
Редкость: Обычный
Сапфир
"""

EMERALD_RU = """Класс предмета: Самоцветы
Редкость: Обычный
Изумруд
"""

TIMELESS_RU = """Класс предмета: Самоцветы
Редкость: Обычный
Вневременной самоцвет
"""

TIME_LOST_RU = """Класс предмета: Самоцветы
Редкость: Обычный
Утерянный алмаз
"""

RING_RU = """Класс предмета: Кольца
Редкость: Редкий
Гибельный вихрь
Золотое кольцо
"""


def test_unique_jewels_data_by_base():
    from pricelens.unique_jewels import UNIQUE_JEWELS, unique_jewels_for_base

    assert len(UNIQUE_JEWELS) == 16
    assert len({jewel.name_en for jewel in UNIQUE_JEWELS}) == 14
    assert len(unique_jewels_for_base("Алмаз")) == 8
    assert len(unique_jewels_for_base("Diamond")) == 8
    assert len(unique_jewels_for_base("Рубин")) == 2
    assert len(unique_jewels_for_base("Сапфир")) == 2
    assert len(unique_jewels_for_base("Изумруд")) == 1
    assert len(unique_jewels_for_base("Вневременной самоцвет")) == 2
    assert len(unique_jewels_for_base("Утерянный алмаз")) == 1
    assert unique_jewels_for_base("Золотое кольцо") == ()


def test_jewel_base_recognizes_ru_and_en_names():
    from pricelens.unique_jewels import jewel_base

    assert jewel_base("Алмаз") == ("Алмаз", "Diamond")
    assert jewel_base("Diamond") == ("Алмаз", "Diamond")
    assert jewel_base("Time-Lost Diamond") == ("Утерянный алмаз", "Time-Lost Diamond")
    assert jewel_base("Утерянный алмаз") == ("Утерянный алмаз", "Time-Lost Diamond")
    assert jewel_base("Вневременной самоцвет") == ("Вневременной самоцвет", "Timeless Jewel")
    assert jewel_base("Золотое кольцо") is None


def test_jewel_choices_for_scanned_jewel_base():
    from pricelens.unique_jewels import jewel_choices_for_item

    choices = jewel_choices_for_item(parse_item_text(DIAMOND_RU))
    assert len(choices) == 8
    assert {jewel.name_en for jewel in choices} == {
        "Controlled Metamorphosis",
        "Flesh Crucible",
        "From Nothing",
        "Heart of the Well",
        "Megalomaniac",
        "Pale Sovereign's Demand",
        "Prism of Belief",
        "The Adorned",
    }
    assert [jewel.name_ru for jewel in jewel_choices_for_item(parse_item_text(RUBY_RU))] == [
        "Великий образ",
        "Раздвоение личности",
    ]
    assert [jewel.name_ru for jewel in jewel_choices_for_item(parse_item_text(SAPPHIRE_RU))] == [
        "Великий образ",
        "Голоса",
    ]
    assert [jewel.name_ru for jewel in jewel_choices_for_item(parse_item_text(TIMELESS_RU))] == [
        "Трагедия героев",
        "Вечная ненависть",
    ]


def test_jewel_choices_empty_for_single_unique_base_and_non_jewel():
    from pricelens.unique_jewels import jewel_choices_for_item

    assert jewel_choices_for_item(parse_item_text(EMERALD_RU)) == ()
    assert jewel_choices_for_item(parse_item_text(TIME_LOST_RU)) == ()
    assert jewel_choices_for_item(parse_item_text(RING_RU)) == ()
    assert jewel_choices_for_item(parse_item_text(UNIQUE_DIAMOND_RU)) == ()
    assert jewel_choices_for_item(None) == ()


def test_jewel_choices_by_dictionary_item_id():
    from pricelens.unique_jewels import jewel_choices_for_item_id

    assert len(jewel_choices_for_item_id("base-diamond")) == 8
    assert len(jewel_choices_for_item_id("base-ruby")) == 2
    assert len(jewel_choices_for_item_id("base-sapphire")) == 2
    assert len(jewel_choices_for_item_id("base-timeless-jewel")) == 2
    assert jewel_choices_for_item_id("base-emerald") == ()
    assert jewel_choices_for_item_id("base-time-lost-diamond") == ()
    assert jewel_choices_for_item_id("base-gold-ring") == ()
    assert jewel_choices_for_item_id("unique-controlled-metamorphosis") == ()
    assert jewel_choices_for_item_id(None) == ()


def test_jewel_item_text_and_unique_trade_query():
    from pricelens.unique_jewels import find_unique_jewel, jewel_item_text

    jewel = find_unique_jewel("Управляемый метаморфоз")
    assert jewel is not None
    base_types = BaseTypes.from_file(CACHE / "base_types.json")
    ru_text = jewel_item_text(jewel, "ru")
    ru_item = parse_item_text(ru_text)
    assert ru_item is not None and ru_item.rarity == "unique"
    assert resolve_names(ru_item, base_types, "ru") == ("Управляемый метаморфоз", "Алмаз")

    en_text = jewel_item_text(jewel, "en")
    en_item = parse_item_text(en_text)
    assert en_item is not None and en_item.rarity == "unique"
    assert resolve_names(en_item, base_types, "en") == ("Controlled Metamorphosis", "Diamond")

    plans = build_query_plans(ru_item, ModStats({"stats": []}), base_types, "ru")
    assert plans
    query = plans[0].query
    assert query["name"] == "Управляемый метаморфоз"
    assert query["type"] == "Алмаз"


def test_cache_dictionary_knows_unique_jewel_names():
    from pricelens.dictionary import Dictionary
    from pricelens.unique_jewels import UNIQUE_JEWELS, find_unique_jewel

    dictionary = Dictionary.from_cache_dir(CACHE)
    for jewel in UNIQUE_JEWELS:
        matches = dictionary.lookup(jewel.name_ru, 0.88)
        assert matches and matches[0][0] == jewel.item_id, (jewel.name_ru, matches[:2])
        found = find_unique_jewel(jewel.name_en)
        assert found is not None and found.name_en == jewel.name_en


def test_unique_jewel_price_from_snapshot():
    from pricelens.unique_jewels import jewel_price_from_snapshot, unique_jewel_price, find_unique_jewel

    snapshot = {
        "items": {
            "pale-sovereigns-demand-diamond": {
                "name_en": "Pale Sovereign's Demand",
                "base_type": "Diamond",
                "price_div": 27.0,
                "corrupted": False,
            },
            "the-adorned-diamond": {
                "name_en": "The Adorned",
                "base_type": "Diamond",
                "price_div": 0.4,
                "corrupted": True,
            },
            "the-adorned-diamond-clean": {
                "name_en": "The Adorned",
                "base_type": "Diamond",
                "price_div": 0.6,
                "corrupted": False,
            },
        }
    }
    assert unique_jewel_price("unique-pale-sovereign-s-demand", snapshot) == 27.0
    assert unique_jewel_price("unique-the-adorned", snapshot) == 0.6
    assert unique_jewel_price("unique-unknown", snapshot) is None
    assert jewel_price_from_snapshot(None, snapshot) is None
    assert jewel_price_from_snapshot(find_unique_jewel("Наказ Бледного владыки"), None) is None
