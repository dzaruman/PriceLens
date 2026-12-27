"""Уникальные самоцветы PoE 2, сгруппированные по базам.

Нужны для выпадающего выбора при сканировании базы самоцвета (например, «Алмаз»),
на которой существует два и более уникальных предметов.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from pricelens.dictionary import normalize


@dataclass(frozen=True)
class UniqueJewel:
    name_ru: str
    name_en: str
    base_ru: str
    base_en: str

    @property
    def item_id(self) -> str:
        slug = re.sub(r"[^a-z0-9]+", "-", self.name_en.lower()).strip("-")
        return f"unique-{slug}"


_UNIQUE_JEWELS: tuple[UniqueJewel, ...] = (
    # Алмаз (Diamond)
    UniqueJewel("Управляемый метаморфоз", "Controlled Metamorphosis", "Алмаз", "Diamond"),
    UniqueJewel("Горн плоти", "Flesh Crucible", "Алмаз", "Diamond"),
    UniqueJewel("Из ничего", "From Nothing", "Алмаз", "Diamond"),
    UniqueJewel("Сердце Колодца", "Heart of the Well", "Алмаз", "Diamond"),
    UniqueJewel("Мания величия", "Megalomaniac", "Алмаз", "Diamond"),
    UniqueJewel("Наказ Бледного владыки", "Pale Sovereign's Demand", "Алмаз", "Diamond"),
    UniqueJewel("Призма убеждений", "Prism of Belief", "Алмаз", "Diamond"),
    UniqueJewel("Былой блеск", "The Adorned", "Алмаз", "Diamond"),
    # Рубин (Ruby)
    UniqueJewel("Великий образ", "Grand Spectrum", "Рубин", "Ruby"),
    UniqueJewel("Раздвоение личности", "Split Personality", "Рубин", "Ruby"),
    # Сапфир (Sapphire)
    UniqueJewel("Великий образ", "Grand Spectrum", "Сапфир", "Sapphire"),
    UniqueJewel("Голоса", "Voices", "Сапфир", "Sapphire"),
    # Изумруд (Emerald)
    UniqueJewel("Великий образ", "Grand Spectrum", "Изумруд", "Emerald"),
    # Утерянный алмаз (Time-Lost Diamond)
    UniqueJewel("Противление тьме", "Against the Darkness", "Утерянный алмаз", "Time-Lost Diamond"),
    # Вневременной самоцвет (Timeless Jewel)
    UniqueJewel("Трагедия героев", "Heroic Tragedy", "Вневременной самоцвет", "Timeless Jewel"),
    UniqueJewel("Вечная ненависть", "Undying Hate", "Вневременной самоцвет", "Timeless Jewel"),
)

UNIQUE_JEWELS: tuple[UniqueJewel, ...] = _UNIQUE_JEWELS

_BASE_BY_NAME: dict[str, tuple[str, str]] = {}
for _base_ru, _base_en in (
    ("Алмаз", "Diamond"),
    ("Рубин", "Ruby"),
    ("Сапфир", "Sapphire"),
    ("Изумруд", "Emerald"),
    ("Утерянный алмаз", "Time-Lost Diamond"),
    ("Вневременной самоцвет", "Timeless Jewel"),
):
    _BASE_BY_NAME[normalize(_base_ru)] = (_base_ru, _base_en)
    _BASE_BY_NAME[normalize(_base_en)] = (_base_ru, _base_en)

_BASE_BY_ID: dict[str, tuple[str, str]] = {}
for _base_ru, _base_en in set(_BASE_BY_NAME.values()):
    _slug = re.sub(r"[^a-z0-9]+", "-", _base_en.lower()).strip("-")
    _BASE_BY_ID[f"base-{_slug}"] = (_base_ru, _base_en)

_JEWELS_BY_BASE_EN: dict[str, tuple[UniqueJewel, ...]] = {}
for _jewel in _UNIQUE_JEWELS:
    _JEWELS_BY_BASE_EN.setdefault(_jewel.base_en, ())
    _JEWELS_BY_BASE_EN[_jewel.base_en] = _JEWELS_BY_BASE_EN[_jewel.base_en] + (_jewel,)

_BY_NAME: dict[str, UniqueJewel] = {}
_BY_ID: dict[str, UniqueJewel] = {}
for _jewel in _UNIQUE_JEWELS:
    _BY_ID.setdefault(_jewel.item_id, _jewel)
    for _name in (_jewel.name_ru, _jewel.name_en):
        _key = normalize(_name)
        if _key:
            _BY_NAME.setdefault(_key, _jewel)


def jewel_base(text: str | None) -> tuple[str, str] | None:
    """База самоцвета по русскому или английскому названию: (base_ru, base_en)."""
    key = normalize(str(text or ""))
    if not key:
        return None
    return _BASE_BY_NAME.get(key)


def unique_jewels_for_base(text: str | None) -> tuple[UniqueJewel, ...]:
    """Уникальные самоцветы, существующие на указанной базе (RU или EN название)."""
    base = jewel_base(text)
    if base is None:
        return ()
    return _JEWELS_BY_BASE_EN.get(base[1], ())


def find_unique_jewel(text: str | None) -> UniqueJewel | None:
    key = normalize(str(text or ""))
    if not key:
        return None
    return _BY_NAME.get(key)


def jewel_by_item_id(item_id: str | None) -> UniqueJewel | None:
    if not item_id:
        return None
    return _BY_ID.get(str(item_id))


def jewel_choices_for_item(item) -> tuple[UniqueJewel, ...]:
    """Варианты уникальных самоцветов для выбора, если сканируется база самоцвета с 2+ униками."""
    if item is None:
        return ()
    base = jewel_base(getattr(item, "base_type", "")) or jewel_base(getattr(item, "name", ""))
    if base is None:
        return ()
    # Если сканируется уже конкретный уникальный самоцвет — выбор не нужен.
    if find_unique_jewel(getattr(item, "name", "")) is not None:
        return ()
    jewels = _JEWELS_BY_BASE_EN.get(base[1], ())
    return jewels if len(jewels) >= 2 else ()


def jewel_choices_for_item_id(item_id: str | None) -> tuple[UniqueJewel, ...]:
    """Варианты уникальных самоцветов по id базы из словаря (base-diamond и т. п.)."""
    if not item_id:
        return ()
    base = _BASE_BY_ID.get(str(item_id))
    if base is None:
        return ()
    jewels = _JEWELS_BY_BASE_EN.get(base[1], ())
    return jewels if len(jewels) >= 2 else ()


def jewel_item_text(jewel: UniqueJewel, language: str = "ru") -> str:
    """Текст предмета для уникального самоцвета, как его копирует игра."""
    if str(language or "").lower().startswith("en"):
        return f"Item Class: Jewels\nRarity: Unique\n{jewel.name_en}\n{jewel.base_en}\n"
    return f"Класс предмета: Самоцветы\nРедкость: Уникальный\n{jewel.name_ru}\n{jewel.base_ru}\n"


def _as_price(value) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        price = float(value)
    except (TypeError, ValueError):
        return None
    return price if price > 0 else None


def jewel_price_from_snapshot(jewel: UniqueJewel | None, snapshot: dict | None) -> float | None:
    """Цена уникального самоцвета (divine) из снимка уникальных цен poe.ninja.

    Записи снимка подбираются по английским названию и базе; при нескольких вариантах
    (обычный и осквернённый) предпочитается неосквернённый, затем более дешёвый.
    """
    if jewel is None or not isinstance(snapshot, dict):
        return None
    items = snapshot.get("items")
    if not isinstance(items, dict):
        return None
    name = normalize(jewel.name_en)
    base = normalize(jewel.base_en)
    best: dict | None = None
    for item in items.values():
        if not isinstance(item, dict):
            continue
        if normalize(str(item.get("name_en") or "")) != name:
            continue
        if normalize(str(item.get("base_type") or "")) != base:
            continue
        price = _as_price(item.get("price_div"))
        if price is None:
            continue
        candidate = dict(item, price_div=price)
        if best is None:
            best = candidate
            continue
        best_corrupted = bool(best.get("corrupted"))
        candidate_corrupted = bool(candidate.get("corrupted"))
        if best_corrupted and not candidate_corrupted:
            best = candidate
        elif best_corrupted == candidate_corrupted and price < best["price_div"]:
            best = candidate
    return best["price_div"] if best is not None else None


def unique_jewel_price(item_id: str | None, snapshot: dict | None) -> float | None:
    """Цена уникального самоцвета по id из словаря (unique-…)."""
    return jewel_price_from_snapshot(jewel_by_item_id(item_id), snapshot)
