from __future__ import annotations

import copy
from dataclasses import dataclass

from pricelens.item_text import Item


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
    out: list[ModFilter] = []
    seen: set[str] = set()
    for mod in item.mods:
        kind = mod.kind if mod.kind in ("implicit", "enchant", "fractured", "desecrated", "rune") else "explicit"
        match = mod_stats.match(mod.text, lang, kind)
        if match is None and mod.raw:
            match = mod_stats.match(mod.raw, lang, kind)
        if match is None or match.stat_id in seen:
            continue
        seen.add(match.stat_id)
        value = None
        if mod.values:
            value = mod.values[0]
        out.append(
            ModFilter(
                stat_id=match.stat_id,
                value=value,
                better=match.better,
                placeholders=match.placeholders,
                text=mod.text,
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
    lang = _lang(language)
    en_base = base_types.base(item.base_type, lang) if item.base_type else None
    if not en_base:
        en_base = base_types.base(item.name, lang) if item.name else None
    if not en_base and lang == "en":
        en_base = item.base_type or item.name or None
    en_name = None
    if item.is_unique:
        en_name = base_types.unique(item.name, lang) if item.name else None
        if not en_name and item.base_type and item.base_type != item.name:
            en_name = base_types.unique(item.base_type, lang)
        if not en_name and lang == "en":
            en_name = item.name or None
        if en_name and not en_base:
            en_base = base_types.unique_base(en_name)
    return en_name, en_base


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
) -> list[QueryPlan]:
    en_name, en_base = resolve_names(item, base_types, language)
    if en_name is None and item.is_unique:
        guess = guess_names(item, "name") if guess_names is not None else None
        if guess is None and base_types is not None and hasattr(base_types, "best_match"):
            guess = base_types.best_match(item.name, language)
        if _unknown_matches(None, guess):
            en_name = guess
    if en_base is None:
        guess = guess_names(item, "base") if guess_names is not None else None
        if guess is None and base_types is not None and hasattr(base_types, "best_match"):
            guess = base_types.best_match(item.base_type or item.name, language)
        if _unknown_matches(None, guess):
            en_base = guess
    if not en_name and not en_base:
        return []

    base_query: dict = {"status": {"option": "online"}}
    if item.is_unique:
        if en_name:
            base_query["name"] = en_name
        if en_base:
            base_query["type"] = en_base
        if not en_name:
            base_query["filters"] = {"type_filters": {"filters": {"rarity": {"option": "unique"}}}}
    else:
        if not en_base:
            return []
        base_query["type"] = en_base
        rarity = item.rarity if item.rarity in ("rare", "magic", "normal", "unique") else "rare"
        base_query["filters"] = {"type_filters": {"filters": {"rarity": {"option": rarity}}}}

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
    total_mods = len(item.mods)
    plans: list[QueryPlan] = []
    seen_queries: list[dict] = []

    def add_plan(name: str, query: dict) -> None:
        if any(query == existing for existing in seen_queries):
            return
        seen_queries.append(query)
        plans.append(QueryPlan(name=name, query=query, matched=len(filters), total_mods=total_mods))

    if filters:
        with_values = [_stat_filter(f, True) for f in filters]
        if any("value" in entry for entry in with_values):
            query = copy.deepcopy(base_query)
            query["stats"] = [{"type": "and", "filters": with_values}]
            add_plan("all_mods", query)
        presence = [_stat_filter(f, False) for f in filters]
        query = copy.deepcopy(base_query)
        query["stats"] = [{"type": "and", "filters": presence}]
        add_plan("mods_presence", query)

    add_plan("base", copy.deepcopy(base_query))
    return plans
