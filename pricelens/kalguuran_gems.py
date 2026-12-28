"""Калгууранские камни умений и поддержки из рунотворческих комбинаций PoE 2.

Камни умений (включая мета-камень «Осколки анимы») ищутся в trade2 только
20 уровня, камни поддержки — без фильтра уровня: у них уровня нет.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from pricelens.dictionary import normalize

GEM_LEVEL = 20
GEM_LEVEL_MIN = 1
GEM_LEVEL_MAX = 20
KALGUURAN_LISTING_LIMIT = 10
ACTIVE_GEM_CATEGORY = "gem.activegem"
META_GEM_CATEGORY = "gem.metagem"
SUPPORT_GEM_CATEGORY = "gem.supportgem"
GEM_CATEGORIES = (ACTIVE_GEM_CATEGORY, META_GEM_CATEGORY, SUPPORT_GEM_CATEGORY)


@dataclass(frozen=True)
class KalguuranGem:
    name_ru: str
    name_en: str
    category: str
    level: int | None = None
    aliases: tuple[str, ...] = ()

    @property
    def item_id(self) -> str:
        slug = re.sub(r"[^a-z0-9]+", "-", self.name_en.lower()).strip("-")
        return f"base-{slug}"

    @property
    def is_support(self) -> bool:
        return self.category == SUPPORT_GEM_CATEGORY


KALGUURAN_SKILL_GEMS: tuple[KalguuranGem, ...] = (
    KalguuranGem("Обмен анимой", "Animus Exchange", ACTIVE_GEM_CATEGORY, GEM_LEVEL),
    KalguuranGem("Осколки анимы", "Animus Splinters", META_GEM_CATEGORY, GEM_LEVEL),
    KalguuranGem("Стылые трупы", "Bitter Dead", ACTIVE_GEM_CATEGORY, GEM_LEVEL),
    KalguuranGem("Проводящие руны", "Conductive Runes", ACTIVE_GEM_CATEGORY, GEM_LEVEL),
    KalguuranGem("Взрывная агония", "Detonate Living", ACTIVE_GEM_CATEGORY, GEM_LEVEL),
    KalguuranGem("Вечный марш", "Eternal March", ACTIVE_GEM_CATEGORY, GEM_LEVEL),
    KalguuranGem("Взрывное преображение", "Explosive Transmutation", ACTIVE_GEM_CATEGORY, GEM_LEVEL),
    KalguuranGem("Фрагменты прошлого", "Fragments Of The Past", ACTIVE_GEM_CATEGORY, GEM_LEVEL),
    KalguuranGem("Кольцо морозного пламени", "Frostflame Nova", ACTIVE_GEM_CATEGORY, GEM_LEVEL),
    KalguuranGem("Мрачные столпы", "Grim Pillars", ACTIVE_GEM_CATEGORY, GEM_LEVEL),
    KalguuranGem("Пустая оболочка", "Hollow Shell", ACTIVE_GEM_CATEGORY, GEM_LEVEL),
    KalguuranGem("Силовые линии", "Leylines", ACTIVE_GEM_CATEGORY, GEM_LEVEL),
    KalguuranGem("Питание веризием", "Powered by Verisium", ACTIVE_GEM_CATEGORY, GEM_LEVEL),
    KalguuranGem("Дождь клинков", "Rain of Blades", ACTIVE_GEM_CATEGORY, GEM_LEVEL),
    KalguuranGem("Отвержение", "Refutation", ACTIVE_GEM_CATEGORY, GEM_LEVEL),
    KalguuranGem("Реликты Калгуура", "Remnants of Kalguur", ACTIVE_GEM_CATEGORY, GEM_LEVEL),
    KalguuranGem("Отталкивание", "Repulsion", ACTIVE_GEM_CATEGORY, GEM_LEVEL),
    KalguuranGem("Рунное отведение", "Runic Reprieve", ACTIVE_GEM_CATEGORY, GEM_LEVEL),
    KalguuranGem("Падение небес", "Skyfall", ACTIVE_GEM_CATEGORY, GEM_LEVEL),
    KalguuranGem("Каскад Трискелиона", "Triskelion Cascade", ACTIVE_GEM_CATEGORY, GEM_LEVEL),
    KalguuranGem("Веризиевые проявления", "Verisium Manifestations", ACTIVE_GEM_CATEGORY, GEM_LEVEL),
    KalguuranGem("Электрический барьер", "Voltaic Barrier", ACTIVE_GEM_CATEGORY, GEM_LEVEL),
    KalguuranGem("Барьерные приспешники", "Wardbound Minions", ACTIVE_GEM_CATEGORY, GEM_LEVEL),
)

KALGUURAN_SUPPORT_GEMS: tuple[KalguuranGem, ...] = (
    KalguuranGem("Сотрясающие руны", "Concussive Runes", SUPPORT_GEM_CATEGORY),
    KalguuranGem("Кулак Калгуура", "Fist Of Kalguur", SUPPORT_GEM_CATEGORY),
    KalguuranGem("Исцеляющие руны", "Healing Runes", SUPPORT_GEM_CATEGORY),
    KalguuranGem(
        "Рунокованные клинки",
        "Runeforged Blades",
        SUPPORT_GEM_CATEGORY,
        aliases=("Руннокованые клинки",),
    ),
    KalguuranGem("Рунное извлечение", "Runic Extraction", SUPPORT_GEM_CATEGORY),
    KalguuranGem("Рунное насыщение", "Runic Infusion", SUPPORT_GEM_CATEGORY),
    KalguuranGem("Очищающее пламя", "Scouring Flame", SUPPORT_GEM_CATEGORY),
)

KALGUURAN_GEMS: tuple[KalguuranGem, ...] = KALGUURAN_SKILL_GEMS + KALGUURAN_SUPPORT_GEMS

_BY_NAME: dict[str, KalguuranGem] = {}
_BY_ID: dict[str, KalguuranGem] = {}
for _gem in KALGUURAN_GEMS:
    _BY_ID[_gem.item_id] = _gem
    for _name in (_gem.name_ru, _gem.name_en, *_gem.aliases):
        _key = normalize(_name)
        if _key:
            _BY_NAME.setdefault(_key, _gem)


def find_gem(text: str | None) -> KalguuranGem | None:
    """Калгууранский камень по русскому/английскому названию (или псевдониму)."""
    key = normalize(str(text or ""))
    if not key:
        return None
    return _BY_NAME.get(key)


def gem_by_item_id(item_id: str | None) -> KalguuranGem | None:
    if not item_id:
        return None
    return _BY_ID.get(str(item_id))


def gem_display_name(gem: KalguuranGem, language: str = "ru") -> str:
    return gem.name_en if str(language or "").strip().lower().startswith("en") else gem.name_ru


def normalize_gem_level(level) -> int:
    try:
        value = int(level)
    except (TypeError, ValueError):
        value = GEM_LEVEL
    return max(GEM_LEVEL_MIN, min(GEM_LEVEL_MAX, value))


def gem_search_text(gem: KalguuranGem, language: str = "ru") -> str:
    """Текст предмета для разбора trade2-запроса по калгуурскому камню."""
    lang = "en" if str(language or "").strip().lower().startswith("en") else "ru"
    if lang == "en":
        item_class = "Support Gems" if gem.is_support else "Skill Gems"
        return f"Item Class: {item_class}\nRarity: Gem\n{gem.name_en}\n"
    item_class = "Камни поддержки" if gem.is_support else "Камни умений"
    return f"Класс предмета: {item_class}\nРедкость: Камень\n{gem.name_ru}\n"


def gem_search_meta(gem: KalguuranGem, level=GEM_LEVEL) -> dict:
    """Метаданные запроса: уровень задаётся только для камней умений."""
    meta = {"rarity": "gem", "base": True}
    if not gem.is_support:
        meta["gem_level"] = normalize_gem_level(level)
    return meta


def search_kalguuran_gem(
    checker,
    gem: KalguuranGem,
    level=GEM_LEVEL,
    language: str = "ru",
    league: str = "",
    chaos_per_div: float = 0.0,
    exalted_per_div: float = 0.0,
    on_progress=None,
):
    """Ищет камень на trade2 и возвращает первые 10 лотов."""
    return checker.check(
        gem_search_text(gem, language),
        language=language,
        league=league,
        chaos_per_div=chaos_per_div,
        exalted_per_div=exalted_per_div,
        selected_filters=[],
        meta=gem_search_meta(gem, level),
        on_progress=on_progress,
        fetch_limit=KALGUURAN_LISTING_LIMIT,
        summary_limit=KALGUURAN_LISTING_LIMIT,
    )
