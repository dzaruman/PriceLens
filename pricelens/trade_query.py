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
    en_name, en_base = resolve_names(item, base_types, language)
    rarity_override = None
    level_override = None
    corrupted_override = None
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
    effective_rarity = rarity_override or item.rarity or "rare"
    effective_unique = effective_rarity == "unique"
    use_base = True
    if isinstance(meta, dict) and "base" in meta:
        use_base = bool(meta.get("base"))
    if use_base and en_name is None and effective_unique:
        guess = guess_names(item, "name") if guess_names is not None else None
        if guess is None and base_types is not None and hasattr(base_types, "best_match"):
            guess = base_types.best_match(item.name, language)
        if _unknown_matches(None, guess):
            en_name = guess
    if use_base and en_base is None:
        guess = guess_names(item, "base") if guess_names is not None else None
        if guess is None and base_types is not None and hasattr(base_types, "best_match"):
            guess = base_types.best_match(item.base_type or item.name, language)
        if _unknown_matches(None, guess):
            en_base = guess
    if use_base and not en_name and not en_base:
        return []

    base_query: dict = {"status": {"option": "online"}}
    rarity = effective_rarity if effective_rarity in ("rare", "magic", "normal", "unique") else "rare"
    if not use_base:
        base_query["filters"] = {"type_filters": {"filters": {"rarity": {"option": rarity}}}}
    elif effective_unique:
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
        base_query["filters"] = {"type_filters": {"filters": {"rarity": {"option": rarity}}}}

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

    if isinstance(meta, dict) and isinstance(meta.get("equipment"), dict):
        equipment_values: dict[str, dict] = {}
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
    total_mods = len(item.mods)
    matched_count = len(filter_groups)
    plans: list[QueryPlan] = []
    seen_queries: list[dict] = []

    def add_plan(name: str, query: dict) -> None:
        if any(query == existing for existing in seen_queries):
            return
        seen_queries.append(query)
        plans.append(QueryPlan(name=name, query=query, matched=matched_count, total_mods=total_mods))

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
            add_plan("all_mods", query)
        presence = _stat_groups(False)
        query = copy.deepcopy(base_query)
        query["stats"] = presence
        add_plan("mods_presence", query)
        relaxed_base = _without_ilvl(base_query)
        if relaxed_base != base_query:
            query = copy.deepcopy(relaxed_base)
            query["stats"] = presence
            add_plan("mods_without_ilvl", query)
    else:
        add_plan("base", copy.deepcopy(base_query))
    return plans
