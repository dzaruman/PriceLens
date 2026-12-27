from __future__ import annotations

import copy
import re
from dataclasses import dataclass

from pricelens.item_text import Item
from pricelens.kalguuran_gems import GEM_CATEGORIES, find_gem

# Псевдо-стат trade2 «# осталось использований (плитки)» / «# uses remaining (Tablets)»:
# в тексте игры это неявное свойство плитки «Осталось зарядов - 10».
TABLET_USES_STAT_ID = "pseudo.pseudo_number_of_uses_remaining"

# Класс предмета из текста игры -> id категории в фильтре type_filters.filters.category trade2.
_CATEGORY_BY_CLASS = {
    # Русские названия классов предметов
    "перчатки": "armour.gloves",
    "перчатка": "armour.gloves",
    "шлемы": "armour.helmet",
    "шлем": "armour.helmet",
    "нательные доспехи": "armour.chest",
    "нательная броня": "armour.chest",
    "сапоги": "armour.boots",
    "сапог": "armour.boots",
    "колчаны": "armour.quiver",
    "колчан": "armour.quiver",
    "щиты": "armour.shield",
    "щит": "armour.shield",
    "башенные щиты": "armour.towershield",
    "таржи": "armour.targe",
    "крестовые щиты": "armour.crestshield",
    "баклеры": "armour.buckler",
    "фокусы": "armour.focus",
    "фокус": "armour.focus",
    "кольца": "accessory.ring",
    "кольцо": "accessory.ring",
    "амулеты": "accessory.amulet",
    "амулет": "accessory.amulet",
    "пояса": "accessory.belt",
    "пояс": "accessory.belt",
    "одноручные мечи": "weapon.onesword",
    "одноручный меч": "weapon.onesword",
    "одноручные топоры": "weapon.oneaxe",
    "одноручный топор": "weapon.oneaxe",
    "одноручные булавы": "weapon.onemace",
    "одноручная булава": "weapon.onemace",
    "двуручные мечи": "weapon.twosword",
    "двуручный меч": "weapon.twosword",
    "двуручные топоры": "weapon.twoaxe",
    "двуручный топор": "weapon.twoaxe",
    "двуручные булавы": "weapon.twomace",
    "двуручная булава": "weapon.twomace",
    "луки": "weapon.bow",
    "лук": "weapon.bow",
    "самострелы": "weapon.crossbow",
    "самострел": "weapon.crossbow",
    "посохи": "weapon.staff",
    "посох": "weapon.staff",
    "боевые посохи": "weapon.warstaff",
    "боевой посох": "weapon.warstaff",
    "жезлы": "weapon.wand",
    "жезл": "weapon.wand",
    "скипетры": "weapon.sceptre",
    "скипетр": "weapon.sceptre",
    "кинжалы": "weapon.dagger",
    "кинжал": "weapon.dagger",
    "когти": "weapon.claw",
    "коготь": "weapon.claw",
    "копья": "weapon.spear",
    "копьё": "weapon.spear",
    "копье": "weapon.spear",
    "кистени": "weapon.flail",
    "кистень": "weapon.flail",
    "талисманы": "weapon.talisman",
    "талисман": "weapon.talisman",
    "удочки": "weapon.rod",
    "камень умения": "gem.activegem",
    "камни умений": "gem.activegem",
    "камень умений": "gem.activegem",
    "камень поддержки": "gem.supportgem",
    "камни поддержки": "gem.supportgem",
    "мета-камень": "gem.metagem",
    "мета камни": "gem.metagem",
    "самоцветы": "jewel",
    "самоцвет": "jewel",
    "флаконы": "flask",
    "флакон": "flask",
    "флакон жизни": "flask.life",
    "флакон маны": "flask.mana",
    "обереги": "flask.charm",
    "оберег": "flask.charm",
    "путевые камни": "map.waystone",
    "путевой камень": "map.waystone",
    "фрагменты карты": "map.fragment",
    "фрагмент карты": "map.fragment",
    "журналы": "map.logbook",
    "журнал": "map.logbook",
    "камни разлома": "map.breachstone",
    "камень разлома": "map.breachstone",
    "плитки": "map.tablet",
    "плитка": "map.tablet",
    "гадальные карты": "card",
    "гадальная карта": "card",
    "реликвии": "sanctum.relic",
    "реликвия": "sanctum.relic",
    "валюта": "currency",
    "предсказания": "currency.omen",
    "предсказание": "currency.omen",
    "руны": "currency.rune",
    "руна": "currency.rune",
    "сферы душ": "currency.soulcore",
    "сфера душ": "currency.soulcore",
    "камни душ": "currency.soulcore",
    "камень душ": "currency.soulcore",
    "идолы": "currency.idol",
    "идол": "currency.idol",
    # Английские названия классов предметов
    "gloves": "armour.gloves",
    "body armours": "armour.chest",
    "body armour": "armour.chest",
    "helmets": "armour.helmet",
    "helmet": "armour.helmet",
    "boots": "armour.boots",
    "shields": "armour.shield",
    "shield": "armour.shield",
    "tower shields": "armour.towershield",
    "targes": "armour.targe",
    "crest shields": "armour.crestshield",
    "bucklers": "armour.buckler",
    "foci": "armour.focus",
    "focus": "armour.focus",
    "quivers": "armour.quiver",
    "quiver": "armour.quiver",
    "rings": "accessory.ring",
    "ring": "accessory.ring",
    "amulets": "accessory.amulet",
    "amulet": "accessory.amulet",
    "belts": "accessory.belt",
    "belt": "accessory.belt",
    "one hand swords": "weapon.onesword",
    "one-handed swords": "weapon.onesword",
    "one hand axes": "weapon.oneaxe",
    "one-handed axes": "weapon.oneaxe",
    "one hand maces": "weapon.onemace",
    "one-handed maces": "weapon.onemace",
    "two hand swords": "weapon.twosword",
    "two-handed swords": "weapon.twosword",
    "two hand axes": "weapon.twoaxe",
    "two-handed axes": "weapon.twoaxe",
    "two hand maces": "weapon.twomace",
    "two-handed maces": "weapon.twomace",
    "bows": "weapon.bow",
    "bow": "weapon.bow",
    "crossbows": "weapon.crossbow",
    "crossbow": "weapon.crossbow",
    "staves": "weapon.staff",
    "staff": "weapon.staff",
    "quarterstaves": "weapon.warstaff",
    "quarterstaff": "weapon.warstaff",
    "wands": "weapon.wand",
    "wand": "weapon.wand",
    "sceptres": "weapon.sceptre",
    "sceptre": "weapon.sceptre",
    "daggers": "weapon.dagger",
    "dagger": "weapon.dagger",
    "claws": "weapon.claw",
    "claw": "weapon.claw",
    "spears": "weapon.spear",
    "spear": "weapon.spear",
    "flails": "weapon.flail",
    "flail": "weapon.flail",
    "talismans": "weapon.talisman",
    "talisman": "weapon.talisman",
    "fishing rods": "weapon.rod",
    "skill gems": "gem.activegem",
    "skill gem": "gem.activegem",
    "support gems": "gem.supportgem",
    "support gem": "gem.supportgem",
    "meta gems": "gem.metagem",
    "meta gem": "gem.metagem",
    "gems": "gem",
    "jewels": "jewel",
    "jewel": "jewel",
    "flasks": "flask",
    "flask": "flask",
    "life flasks": "flask.life",
    "life flask": "flask.life",
    "mana flasks": "flask.mana",
    "mana flask": "flask.mana",
    "charms": "flask.charm",
    "charm": "flask.charm",
    "waystones": "map.waystone",
    "waystone": "map.waystone",
    "map fragments": "map.fragment",
    "map fragment": "map.fragment",
    "logbooks": "map.logbook",
    "logbook": "map.logbook",
    "breachstones": "map.breachstone",
    "breachstone": "map.breachstone",
    "tablets": "map.tablet",
    "tablet": "map.tablet",
    "divination cards": "card",
    "divination card": "card",
    "relics": "sanctum.relic",
    "relic": "sanctum.relic",
    "currency": "currency",
    "omens": "currency.omen",
    "omen": "currency.omen",
    "runes": "currency.rune",
    "rune": "currency.rune",
    "soul cores": "currency.soulcore",
    "soul core": "currency.soulcore",
    "idols": "currency.idol",
    "idol": "currency.idol",
}

_CLASS_NORM_RE = re.compile(r"[^0-9a-zа-я]+")


def resolve_category(item: Item) -> str | None:
    """Категория trade2 по классу предмета из текста игры (или None, если неизвестна)."""
    raw = str(getattr(item, "item_class", "") or "").strip().lower().replace("ё", "е")
    if not raw:
        return None
    key = " ".join(_CLASS_NORM_RE.sub(" ", raw).split())
    if not key:
        return None
    if key in _CATEGORY_BY_CLASS:
        return _CATEGORY_BY_CLASS[key]
    # Иногда класс приходит с уточнением в скобках или лишними словами — ищем вхождение.
    for name, category in sorted(_CATEGORY_BY_CLASS.items(), key=lambda pair: -len(pair[0])):
        if name in key:
            return category
    return None


@dataclass
class ModFilter:
    stat_id: str
    value: float | None = None
    better: int = 1
    placeholders: int = 1
    text: str = ""
    min_value: float | None = None
    max_value: float | None = None


@dataclass
class QueryPlan:
    name: str
    query: dict
    matched: int
    total_mods: int


def _lang(language: str | None) -> str:
    return "en" if str(language or "").lower().startswith("en") else "ru"


def match_mods(item: Item, mod_stats, language: str = "ru") -> list[ModFilter]:
    lang = _lang(language)
    weapon = bool(getattr(item, "is_weapon", False))
    out: list[ModFilter] = []
    seen: set[str] = set()
    for mod in item.mods:
        mod_kind = mod.kind if mod.kind in ("implicit", "enchant", "fractured", "desecrated", "rune") else "explicit"
        for line in mod.stat_lines():
            kind = line.kind if line.kind in ("implicit", "enchant", "fractured", "desecrated", "rune") else mod_kind
            match = mod_stats.match(line.text, lang, kind, weapon=weapon)
            if match is None and line.raw:
                match = mod_stats.match(line.raw, lang, kind, weapon=weapon)
            if match is None or match.stat_id in seen:
                continue
            seen.add(match.stat_id)
            value = None
            if line.values:
                value = line.values[0]
            out.append(
                ModFilter(
                    stat_id=match.stat_id,
                    value=value,
                    better=match.better,
                    placeholders=match.placeholders,
                    text=line.text,
                )
            )
    return out


def _stat_filter(mod_filter: ModFilter, with_value: bool) -> dict:
    entry = {"id": mod_filter.stat_id, "disabled": False}
    if not with_value:
        return entry
    value_bounds: dict = {}
    if mod_filter.min_value is not None:
        try:
            value_bounds["min"] = float(mod_filter.min_value)
        except (TypeError, ValueError):
            pass
    if mod_filter.max_value is not None:
        try:
            value_bounds["max"] = float(mod_filter.max_value)
        except (TypeError, ValueError):
            pass
    if not value_bounds and mod_filter.value is not None and mod_filter.placeholders == 1 and mod_filter.better != 0:
        try:
            value = float(mod_filter.value)
        except (TypeError, ValueError):
            value = None
        if value is not None:
            if mod_filter.better < 0:
                value_bounds["max"] = value
            else:
                value_bounds["min"] = value
    if value_bounds:
        entry["value"] = value_bounds
    return entry


def resolve_names(item: Item, base_types, language: str = "ru") -> tuple[str | None, str | None]:
    """Названия для запроса trade2 на языке игры.

    У trade2 две независимые базы: ru.pathofexile.com принимает русские названия,
    www.pathofexile.com — английские. Поэтому для русской игры возвращаем канонические
    русские названия, для английской — английские, без перевода между базами.
    """
    lang = _lang(language)
    # Калгууранские камни: русское название из игры может не совпадать с trade2_bases,
    # поэтому имя берём из собственного списка камней на нужном языке.
    gem = find_gem(item.base_type) or find_gem(item.name)
    query_base = None
    if gem is not None:
        query_base = gem.name_ru if lang == "ru" else gem.name_en

    def resolve_base(source: str | None) -> str | None:
        if not source:
            return None
        resolver = getattr(base_types, "search_base", None)
        if resolver is not None:
            return resolver(source, lang)
        return base_types.base(source, lang)

    if not query_base:
        query_base = resolve_base(item.base_type) or resolve_base(item.name)

    def resolve_unique(source: str | None) -> str | None:
        if not source:
            return None
        resolver = getattr(base_types, "search_unique", None)
        if resolver is not None:
            return resolver(source, lang)
        return base_types.unique(source, lang)

    query_name = None
    if item.is_unique:
        query_name = resolve_unique(item.name)
        if not query_name and item.base_type and item.base_type != item.name:
            query_name = resolve_unique(item.base_type)
        if not query_name and lang == "en":
            query_name = item.name or None
        if query_name and not query_base:
            query_base = base_types.unique_base(query_name, lang)
    return query_name, query_base


def _without_ilvl(query: dict) -> dict:
    relaxed = copy.deepcopy(query)
    filters = relaxed.get("filters")
    if not isinstance(filters, dict):
        return relaxed
    type_filters = filters.get("type_filters")
    if isinstance(type_filters, dict):
        inner = type_filters.get("filters")
        if isinstance(inner, dict):
            inner.pop("ilvl", None)
            if not inner:
                type_filters.pop("filters", None)
        if not type_filters:
            filters.pop("type_filters", None)
    if not filters:
        relaxed.pop("filters", None)
    return relaxed


def _unknown_matches(known: str | None, candidate: str | None) -> bool:
    if not candidate:
        return False
    if known and candidate.strip().lower() == known.strip().lower():
        return True
    candidate_low = candidate.strip().lower()
    return bool(candidate_low) and any(ch.isalnum() for ch in candidate_low) and candidate_low not in ("unknown", "?")


def build_query_plans(
    item: Item,
    mod_stats,
    base_types,
    language: str = "ru",
    selected_stat_ids=None,
    stat_values=None,
    guess_names=None,
    selected_filters=None,
    meta=None,
) -> list[QueryPlan]:
    query_name, query_base = resolve_names(item, base_types, language)
    rarity_override = None
    level_override = None
    corrupted_override = None
    identified_override = None
    if isinstance(meta, dict):
        if meta.get("rarity"):
            rarity_override = str(meta.get("rarity")).lower()
        if meta.get("level") not in (None, ""):
            try:
                level_override = int(meta.get("level"))
            except (TypeError, ValueError):
                level_override = None
        if "corrupted" in meta:
            corrupted_override = bool(meta.get("corrupted"))
        if "identified" in meta:
            identified_override = bool(meta.get("identified"))
        elif "unidentified" in meta:
            identified_override = not bool(meta.get("unidentified"))
    if identified_override is None:
        identified_override = bool(getattr(item, "identified", True))
    sockets_override = None
    if isinstance(meta, dict) and meta.get("sockets") not in (None, ""):
        try:
            sockets_override = int(meta.get("sockets"))
        except (TypeError, ValueError):
            sockets_override = None
        if sockets_override is not None and sockets_override <= 0:
            sockets_override = None
    effective_rarity = rarity_override or item.rarity or "rare"
    effective_unique = effective_rarity == "unique"
    category = resolve_category(item)
    gem = (
        find_gem(query_base)
        or find_gem(query_name)
        or find_gem(item.base_type)
        or find_gem(item.name)
    )
    if gem is not None:
        category = gem.category
    is_gem = (
        gem is not None
        or effective_rarity == "gem"
        or category in GEM_CATEGORIES
    )
    uses_remaining = getattr(item, "uses_remaining", None)
    usage_entry = None
    if isinstance(uses_remaining, int) and not isinstance(uses_remaining, bool) and uses_remaining >= 0:
        usage_entry = {
            "id": TABLET_USES_STAT_ID,
            "disabled": False,
            "value": {"min": uses_remaining, "max": uses_remaining},
        }
    # Плитки всегда ищутся по выбранной базе (например, «Плитка Экспедиции» / Expedition Tablet),
    # независимо от переключателя «База».
    is_tablet = category == "map.tablet" or usage_entry is not None
    # У валютных предметов (Начертанный Ультиматум, Бария джинна и т. п.) на trade2 нет
    # редкости normal/rare/unique — фильтр редкости даёт 0 лотов, поэтому ищем только по базе.
    is_currency = effective_rarity == "currency"
    use_base = True
    if isinstance(meta, dict) and "base" in meta:
        use_base = bool(meta.get("base"))
    if is_tablet or is_gem or is_currency:
        use_base = True
    if use_base and query_name is None and effective_unique:
        guess = guess_names(item, "name") if guess_names is not None else None
        if guess is None and base_types is not None and hasattr(base_types, "best_match"):
            guess = base_types.best_match(item.name, language)
        if _unknown_matches(None, guess):
            query_name = guess
    if use_base and query_base is None:
        guess = guess_names(item, "base") if guess_names is not None else None
        if guess is None and base_types is not None and hasattr(base_types, "best_match"):
            guess = base_types.best_match(item.base_type or item.name, language)
        if _unknown_matches(None, guess):
            query_base = guess
    if use_base and not query_name and not query_base:
        return []

    # Только лоты с мгновенным выкупом (Instant Buyout / «Мгновенный выкуп»).
    base_query: dict = {"status": {"option": "securable"}}
    rarity = effective_rarity if effective_rarity in ("rare", "magic", "normal", "unique") else "rare"

    def add_category(query: dict) -> None:
        if not category:
            return
        type_filters = (
            query.setdefault("filters", {})
            .setdefault("type_filters", {})
            .setdefault("filters", {})
        )
        type_filters.setdefault("category", {"option": category})

    gem_level = None
    if isinstance(meta, dict) and meta.get("gem_level") not in (None, ""):
        try:
            gem_level = int(meta.get("gem_level"))
        except (TypeError, ValueError):
            gem_level = None
    if gem_level is None and gem is not None:
        gem_level = gem.level

    if is_gem:
        # У камней нет редкости: trade2 ищет их по типу и категории (gem.activegem и т. п.),
        # а уровень камня задаётся отдельным фильтром misc_filters.gem_level.
        if not query_base:
            return []
        base_query["type"] = query_base
        add_category(base_query)
        if gem_level and gem_level > 0:
            misc_filters = (
                base_query.setdefault("filters", {})
                .setdefault("misc_filters", {})
                .setdefault("filters", {})
            )
            misc_filters["gem_level"] = {"min": gem_level, "max": gem_level}
    elif not use_base:
        base_query["filters"] = {"type_filters": {"filters": {"rarity": {"option": rarity}}}}
        add_category(base_query)
    elif effective_unique:
        if query_name:
            base_query["name"] = query_name
        if query_base:
            base_query["type"] = query_base
        if not query_name:
            base_query["filters"] = {"type_filters": {"filters": {"rarity": {"option": "unique"}}}}
            add_category(base_query)
    else:
        if not query_base:
            return []
        base_query["type"] = query_base
        if not is_currency:
            base_query["filters"] = {"type_filters": {"filters": {"rarity": {"option": rarity}}}}
        add_category(base_query)

    # Уровень предмета у плиток не учитывается: на trade2 он не влияет на ценность, а фильтр ilvl
    # отсекал дешёвые лоты с уровнем ниже уровня плитки (на сайте этот фильтр не задаётся).
    if is_tablet:
        level_override = None
    if level_override is not None and level_override > 0:
        type_filters = (
            base_query.setdefault("filters", {})
            .setdefault("type_filters", {})
            .setdefault("filters", {})
        )
        type_filters["ilvl"] = {"min": level_override}
    if corrupted_override is not None:
        misc_filters = (
            base_query.setdefault("filters", {})
            .setdefault("misc_filters", {})
            .setdefault("filters", {})
        )
        misc_filters["corrupted"] = {"option": "true" if corrupted_override else "false"}
    if not identified_override:
        misc_filters = (
            base_query.setdefault("filters", {})
            .setdefault("misc_filters", {})
            .setdefault("filters", {})
        )
        misc_filters["identified"] = {"option": "false"}

    equipment_values: dict[str, dict] = {}
    if isinstance(meta, dict) and isinstance(meta.get("equipment"), dict):
        for key in ("dps", "pdps", "edps", "aps", "crit", "damage"):
            bounds = meta["equipment"].get(key)
            if not isinstance(bounds, dict):
                continue
            value_bounds: dict[str, float] = {}
            for bound_key in ("min", "max"):
                raw_value = bounds.get(bound_key)
                if raw_value is None:
                    continue
                try:
                    value_bounds[bound_key] = float(raw_value)
                except (TypeError, ValueError):
                    continue
            if value_bounds:
                equipment_values[key] = value_bounds
    if sockets_override is not None:
        # «Гнёзда» на trade2: equipment_filters.rune_sockets (улучшаемые гнёзда под руны).
        equipment_values["rune_sockets"] = {"min": sockets_override}
    if equipment_values:
        (
            base_query.setdefault("filters", {})
            .setdefault("equipment_filters", {})
            .__setitem__("filters", equipment_values)
        )

    filter_groups: list[list[ModFilter]] = []
    if selected_filters is not None:
        seen_groups: set[tuple[str, ...]] = set()
        for entry in selected_filters:
            if not isinstance(entry, dict):
                continue
            stat_ids: list[str] = []
            raw_ids = entry.get("stat_ids")
            if isinstance(raw_ids, (list, tuple)):
                for value in raw_ids:
                    text = str(value or "")
                    if text and text not in stat_ids:
                        stat_ids.append(text)
            if not stat_ids:
                stat_id = str(entry.get("stat_id") or "")
                if stat_id:
                    stat_ids.append(stat_id)
            if not stat_ids:
                continue
            key = tuple(stat_ids)
            if key in seen_groups:
                continue
            seen_groups.add(key)
            filter_groups.append(
                [
                    ModFilter(
                        stat_id=stat_id,
                        min_value=entry.get("min"),
                        max_value=entry.get("max"),
                    )
                    for stat_id in stat_ids
                ]
            )
    else:
        filters = match_mods(item, mod_stats, language)
        if selected_stat_ids is not None:
            allowed = set(selected_stat_ids)
            filters = [filter_ for filter_ in filters if filter_.stat_id in allowed]
        if stat_values is not None:
            for filter_ in filters:
                bounds = stat_values.get(filter_.stat_id)
                if not isinstance(bounds, dict):
                    continue
                if bounds.get("min") is not None:
                    filter_.min_value = bounds.get("min")
                if bounds.get("max") is not None:
                    filter_.max_value = bounds.get("max")
        filter_groups = [[filter_] for filter_ in filters]
    if is_gem:
        # Описание камня (теги, текст умения) — не моды предмета: поиск идёт по базе.
        filter_groups = []
    total_mods = 0 if is_gem else len(item.mods)
    matched_count = len(filter_groups)
    plans: list[QueryPlan] = []
    seen_queries: list[dict] = []

    def add_plan(name: str, query: dict) -> None:
        if any(query == existing for existing in seen_queries):
            return
        seen_queries.append(query)
        plans.append(QueryPlan(name=name, query=query, matched=matched_count, total_mods=total_mods))

    has_usage_filter = any(
        filter_.stat_id == TABLET_USES_STAT_ID
        for group in filter_groups
        for filter_ in group
    )
    # В окне прайс-чека модов свойство зарядов есть в списке свойств и управляется его галочкой;
    # в окне плитки (без списка свойств) фильтр зарядов добавляется автоматически.
    ui_manages_usage = (
        isinstance(meta, dict) and bool(meta.get("tablet")) and selected_filters is not None
    )
    auto_usage_entry = (
        usage_entry
        if usage_entry is not None and not has_usage_filter and not ui_manages_usage
        else None
    )

    def add_plan_with_usage(name: str, query: dict) -> None:
        """Добавляет план поиска; для плиток в запросе остаётся фильтр числа зарядов."""
        if auto_usage_entry is not None:
            with_usage = copy.deepcopy(query)
            stats = with_usage.get("stats")
            if isinstance(stats, list):
                stats.append({"type": "and", "filters": [copy.deepcopy(auto_usage_entry)]})
            else:
                with_usage["stats"] = [{"type": "and", "filters": [copy.deepcopy(auto_usage_entry)]}]
            add_plan(name, with_usage)
            return
        add_plan(name, copy.deepcopy(query))

    def _stat_groups(with_values: bool) -> list[dict]:
        groups: list[dict] = []
        and_entries: list[dict] = []
        for group in filter_groups:
            entries = [_stat_filter(filter_, with_values) for filter_ in group]
            if len(entries) == 1:
                and_entries.append(entries[0])
            elif entries:
                groups.append({"type": "count", "value": {"min": 1}, "filters": entries})
        if and_entries:
            groups.insert(0, {"type": "and", "filters": and_entries})
        return groups

    if filter_groups:
        with_values = _stat_groups(True)
        if any(
            "value" in entry
            for group in with_values
            for entry in group.get("filters", [])
        ):
            query = copy.deepcopy(base_query)
            query["stats"] = with_values
            add_plan_with_usage("all_mods", query)
        presence = _stat_groups(False)
        query = copy.deepcopy(base_query)
        query["stats"] = presence
        add_plan_with_usage("mods_presence", query)
        relaxed_base = _without_ilvl(base_query)
        if relaxed_base != base_query:
            query = copy.deepcopy(relaxed_base)
            query["stats"] = presence
            add_plan_with_usage("mods_without_ilvl", query)
    else:
        add_plan_with_usage("base", base_query)
    return plans
