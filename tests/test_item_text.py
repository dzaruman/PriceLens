from pricelens.item_text import parse_item_text


RARE_EN = """Item Class: Bows
Rarity: Rare
Oblivion Strike
Rider Bow
--------
Physical Damage: 36-61
Elemental Damage: 27-36 (fire), 9-13 (cold), 5-82 (lightning)
Critical Hit Chance: 5.00%
Attacks per Second: 1.20
--------
Requires: Level 51, 103 (augmented) Dex
--------
Item Level: 80
--------
{ Prefix Modifier "Shocking" (Tier: 4) — Damage, Elemental, Lightning, Attack }
Adds 5(1-5) to 82(62-89) Lightning Damage
{ Prefix Modifier "Scorching" (Tier: 5) — Damage, Elemental, Fire, Attack }
Adds 27(20-30) to 36(31-46) Fire Damage
{ Suffix Modifier "of Radiance" (Tier: 1) — Attack }
+57(41-60) to Accuracy Rating
15% increased Light Radius
"""

UNIQUE_EN = """Item Class: Foci
Rarity: Unique
The Eternal Spark
Crystal Focus
--------
Energy Shield: 44 (augmented)
--------
Requires: Level 26, 43 (augmented) Int
--------
Item Level: 81
--------
{ Unique Modifier — Defences }
56(50-70)% increased Energy Shield
{ Unique Modifier — Mana }
+26(20-30)% to Lightning Resistance
--------
A flash of blue, a stormcloud's kiss,
her motionless dance the pulse of bliss
"""

RARE_RU = """Класс предмета: Кольца
Редкость: Редкий
Гибельный вихрь
Золотое кольцо
--------
Качество: +20%
--------
Уровень предмета: 84
--------
{ Префикс "Живучий" (Уровень: 3) — Здоровье }
+70(60-79) к максимуму здоровья
{ Суффикс "огня" (Уровень: 2) — Стихия, Огонь, Сопротивление }
+30(25-30)% к сопротивлению огню
{ Префикс "Проворный" (Уровень: 1) — Скорость }
25(20-25)% повышение скорости передвижения
--------
Осквернено
"""


def test_parse_rare_bow_extracts_header_and_mods():
    item = parse_item_text(RARE_EN)
    assert item is not None
    assert item.rarity == "rare"
    assert item.name == "Oblivion Strike"
    assert item.base_type == "Rider Bow"
    assert item.item_class == "Bows"
    assert item.item_level == 80
    assert item.corrupted is False
    assert len(item.mods) == 3
    first = item.mods[0]
    assert first.text == "Adds 5 to 82 Lightning Damage"
    assert first.values == [5, 82]
    assert first.kind == "explicit"
    assert first.affix == "prefix"
    assert first.name == "Shocking"
    assert first.tier == 4
    last = item.mods[-1]
    assert last.affix == "suffix"
    assert last.tier == 1
    assert [line.text for line in last.stat_lines()] == [
        "+57 to Accuracy Rating",
        "15% increased Light Radius",
    ]
    assert [line.values for line in last.stat_lines()] == [[57], [15]]


def test_parse_unique_extracts_name_base_and_tagged_mods():
    item = parse_item_text(UNIQUE_EN)
    assert item is not None
    assert item.is_unique
    assert item.name == "The Eternal Spark"
    assert item.base_type == "Crystal Focus"
    assert item.item_level == 81
    assert len(item.mods) == 2
    assert item.mods[0].text == "56% increased Energy Shield"
    assert item.mods[0].values == [56]
    assert item.mods[1].text == "+26% to Lightning Resistance"
    assert item.mods[1].values == [26]


def test_parse_russian_rare_and_flags():
    item = parse_item_text(RARE_RU)
    assert item is not None
    assert item.rarity == "rare"
    assert item.name == "Гибельный вихрь"
    assert item.base_type == "Золотое кольцо"
    assert item.item_class == "Кольца"
    assert item.item_level == 84
    assert item.quality == 20
    assert item.corrupted is True
    assert len(item.mods) == 3
    assert item.mods[0].text == "+70 к максимуму здоровья"
    assert item.mods[0].values == [70]
    assert item.mods[1].text == "+30% к сопротивлению огню"
    assert item.mods[1].values == [30]
    assert item.mods[2].text == "25% повышение скорости передвижения"
    assert item.mods[2].values == [25]


def test_parse_item_text_without_rarity_returns_none():
    assert parse_item_text("") is None
    assert parse_item_text("просто какой-то текст в буфере") is None


def test_parse_plain_implicit_mod_line():
    text = """Item Class: Rings
Rarity: Rare
Test Ring
Gold Ring
--------
Item Level: 80
--------
+10% to Fire Resistance (implicit)
--------
+50 to maximum Life
"""
    item = parse_item_text(text)
    assert item is not None
    assert len(item.mods) == 2
    assert item.mods[0].kind == "implicit"
    assert item.mods[0].text == "+10% to Fire Resistance"
    assert item.mods[0].values == [10]
    assert item.mods[1].kind == "explicit"
    assert item.mods[1].values == [50]


def test_parse_rune_mod_kind_and_rune_suffix():
    text = """Класс предмета: Перчатки
Редкость: Редкий
Тестовые перчатки
Изысканные перчатки
--------
Уровень предмета: 80
--------
+15% к сопротивлению огню (rune)
"""
    item = parse_item_text(text)
    assert item is not None
    assert len(item.mods) == 1
    assert item.mods[0].kind == "rune"
    assert item.mods[0].text == "+15% к сопротивлению огню"


def test_parse_russian_unique_rarity_variants():
    for value in ("Уникальный", "Уникум", "Уникальное", "Уникальный предмет"):
        item = parse_item_text(f"Класс предмета: Перчатки\nРедкость: {value}\nСуставчатая смерть\nИзысканные перчатки\n")
        assert item is not None
        assert item.rarity == "unique"
        assert item.name == "Суставчатая смерть"
        assert item.base_type == "Изысканные перчатки"


def test_parse_desecrated_hybrid_prefix_groups_stat_lines():
    text = """Класс предмета: Двуручные мечи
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
    item = parse_item_text(text)
    assert item is not None
    assert len(item.mods) == 2
    desecrated = item.mods[1]
    assert desecrated.kind == "desecrated"
    assert desecrated.affix == "prefix"
    assert desecrated.tier == 8
    assert [line.text for line in desecrated.stat_lines()] == [
        "45% увеличение физического урона",
        "+70 к меткости",
    ]
    assert [line.values for line in desecrated.stat_lines()] == [[45], [70]]


def test_parse_rare_item_with_unusable_warning_before_name_section():
    text = """Класс предмета: Двуручные мечи
Редкость: Редкий
Вы не можете использовать этот предмет, его параметры не будут учтены
--------
Вражеский секач
Меч предков
--------
Уровень предмета: 77
--------
{ Префикс "Гладиаторский" (Уровень: 6) — Урон, Физический, Атака }
29(25-34)% увеличение физического урона
--------
Осквернено
"""
    item = parse_item_text(text)
    assert item is not None
    assert item.rarity == "rare"
    assert item.name == "Вражеский секач"
    assert item.base_type == "Меч предков"
    assert [mod.text for mod in item.mods] == ["29% увеличение физического урона"]
    assert all("не можете использовать" not in mod.text for mod in item.mods)



def test_parse_weapon_properties_and_dps():
    item = parse_item_text(RARE_EN)
    assert item is not None
    assert item.is_weapon is True
    assert item.physical_damage == (36.0, 61.0)
    assert item.elemental_damages == [(27.0, 36.0), (9.0, 13.0), (5.0, 82.0)]
    assert item.attacks_per_second == 1.2
    assert item.crit_chance == 5.0
    assert item.weapon_dps() == {"dps": 161.4, "pdps": 58.2, "edps": 103.2}


def test_parse_weapon_properties_russian_and_no_dps_for_non_weapon():
    text = """Класс предмета: Одноручные мечи
Редкость: Редкий
Тестовый меч
Длинный меч
--------
Физический урон: 45-90 (augmented)
Атак в секунду: 1.50
--------
Уровень предмета: 70
--------
+10 к силе
"""
    item = parse_item_text(text)
    assert item is not None
    assert item.is_weapon is True
    assert item.physical_damage == (45.0, 90.0)
    assert item.attacks_per_second == 1.5
    assert item.weapon_dps() == {"dps": 101.25, "pdps": 101.25, "edps": 0.0}

    ring = parse_item_text(RARE_RU)
    assert ring is not None
    assert ring.is_weapon is False
    assert ring.weapon_dps() is None


def test_parse_tablet_usage_line_is_ignored_as_meta():
    ru = parse_item_text(
        "Редкость: Обычный\n"
        "Плитка Храма\n"
        "--------\n"
        "Уровень предмета: 80\n"
        "--------\n"
        "Можно использовать в личной Машине картоходца для добавления свойств...\n"
        "--------\n"
        "+10 к силе\n"
    )
    assert ru is not None
    assert [mod.text for mod in ru.mods] == ["+10 к силе"]
    assert ru.base_type == "Плитка Храма"

    en = parse_item_text(
        "Rarity: Magic\n"
        "Collector's Temple Tablet\n"
        "--------\n"
        "Can be used in your personal Map Device to add modifiers...\n"
        "--------\n"
        "+10 to Strength\n"
    )
    assert en is not None
    assert [mod.text for mod in en.mods] == ["+10 to Strength"]


def test_parse_tablet_charges_line_stores_uses_remaining():
    ru = parse_item_text(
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
        "27% повышение количества золота, выпадающего на карте\n"
    )
    assert ru is not None
    assert ru.uses_remaining == 10
    assert ru.item_class == "Плитки"
    assert ru.base_type == "Плитка Экспедиции"
    assert any(mod.text == "Осталось зарядов - 10" for mod in ru.mods)

    en = parse_item_text(
        "Item Class: Tablets\n"
        "Rarity: Rare\n"
        "Mythic Liturgy\n"
        "Expedition Tablet\n"
        "--------\n"
        "Item Level: 82\n"
        "--------\n"
        "Adds a Kalguuran Expedition to a Map\n"
        "20 uses remaining\n"
    )
    assert en is not None
    assert en.uses_remaining == 20
    assert any(mod.text == "20 uses remaining" for mod in en.mods)

    single = parse_item_text(
        "Item Class: Tablets\n"
        "Rarity: Normal\n"
        "Irradiated Tablet\n"
        "--------\n"
        "Adds Irradiated to a Map 1 use remaining\n"
    )
    assert single is not None
    assert single.uses_remaining == 1


def test_parse_unidentified_flag_ru_and_en():
    ru = parse_item_text(
        "Класс предмета: Кольца\n"
        "Редкость: Редкий\n"
        "Золотое кольцо\n"
        "--------\n"
        "Уровень предмета: 80\n"
        "--------\n"
        "Неопознано\n"
    )
    assert ru is not None and ru.identified is False
    en = parse_item_text(
        "Item Class: Rings\n"
        "Rarity: Rare\n"
        "Gold Ring\n"
        "--------\n"
        "Item Level: 80\n"
        "--------\n"
        "Unidentified\n"
    )
    assert en is not None and en.identified is False
    identified = parse_item_text(RARE_RU)
    assert identified is not None and identified.identified is True


def test_parse_russian_area_level_is_meta_line_not_mod():
    ultimatum = parse_item_text(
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
    assert ultimatum is not None
    assert ultimatum.rarity == "currency"
    assert ultimatum.item_class == "Начертанные Ультиматумы"
    assert ultimatum.base_type == "Начертанный Ультиматум"
    assert ultimatum.item_level == 81
    assert [mod.text for mod in ultimatum.mods] == ["Трусливый"]

    barya = parse_item_text(
        "Класс предмета: Монеты испытаний\n"
        "Редкость: Валюта\n"
        "Бария джинна\n"
        "--------\n"
        "Уровень области: 80\n"
        "--------\n"
        "Уровень предмета: 81\n"
    )
    assert barya is not None
    assert barya.rarity == "currency"
    assert barya.base_type == "Бария джинна"
    assert barya.item_level == 81
    assert barya.mods == []
