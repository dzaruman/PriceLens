from __future__ import annotations

import hashlib
import json
import sys
import time
from dataclasses import dataclass, field, replace
from pathlib import Path

from pricelens.item_text import Item, parse_item_text
from pricelens.mod_stats import BaseTypes, ModStats, strip_trade_tags
from pricelens.price_estimate import estimate_from_listings
from pricelens.trade_client import TradeClient, search_url
from pricelens.trade_query import QueryPlan, build_query_plans

def _currency_ru_path() -> Path:
    candidates: list[Path] = []
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        candidates.append(exe_dir / "cache" / "ru_names.json")
        candidates.append(exe_dir.parent / "cache" / "ru_names.json")
    candidates.append(Path(__file__).resolve().parent.parent / "cache" / "ru_names.json")
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return candidates[-1]


_CURRENCY_RU_PATH = _currency_ru_path()
_CURRENCY_ALIASES = {
    "mirror": "mirror",
    "orb of kalandra": "mirror",
    "mirror of kalandra": "mirror",
    "regal": "regal",
    "regal orb": "regal",
    "exalted": "exalted",
    "exalted orb": "exalted",
    "chaos": "chaos",
    "chaos orb": "chaos",
    "divine": "divine",
    "divine orb": "divine",
    "alchemy": "alch",
    "orb of alchemy": "alch",
    "annulment": "annul",
    "orb of annulment": "annul",
    "augmentation": "aug",
    "orb of augmentation": "aug",
    "chance": "chance",
    "orb of chance": "chance",
    "vaal": "vaal",
    "vaal orb": "vaal",
}
_currency_cache: dict[str, str] | None = None
_FALLBACK_RU_CURRENCY = {
    "regal": "Сфера царей",
    "exalted": "Сфера возвышения",
    "chaos": "Сфера хаоса",
    "divine": "Божественная сфера",
    "mirror": "Зеркало Каландры",
    "alch": "Сфера алхимии",
    "annul": "Сфера отмены",
    "aug": "Сфера усиления",
    "chance": "Сфера удачи",
    "vaal": "Сфера ваал",
}


def _currency_map() -> dict[str, str]:
    global _currency_cache
    if _currency_cache is not None:
        return _currency_cache
    mapping: dict[str, str] = {}
    try:
        data = json.loads(_CURRENCY_RU_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        data = {}
    items = data.get("items") if isinstance(data, dict) else None
    if isinstance(items, dict):
        for key, value in items.items():
            if not isinstance(value, dict):
                continue
            en = str(value.get("name_en") or "").strip().lower()
            ru = str(value.get("name_ru") or "").strip()
            if en and ru:
                mapping[en] = ru
    _currency_cache = mapping
    return mapping


def russian_currency_name(currency: str) -> str:
    key = str(currency or "").strip().lower()
    if not key:
        return ""
    alias = _CURRENCY_ALIASES.get(key)
    if alias:
        if alias in _currency_map():
            return _currency_map()[alias]
        return f"__{alias}__"
    mapping = _currency_map()
    if key in mapping:
        return mapping[key]
    for en_name, ru_name in mapping.items():
        if key in en_name or en_name in key:
            return ru_name
    return ""


def _currency_label(price: dict, language: str = "ru") -> str:
    amount = price.get("amount")
    if amount is None:
        return ""
    try:
        value = float(amount)
        amount_text = str(int(value)) if value.is_integer() else f"{value:g}"
    except (TypeError, ValueError):
        amount_text = str(amount)
    currency = str(price.get("currency") or "").strip().lower()
    if language == "en":
        if "divine" in currency:
            unit = "divine"
        elif "chaos" in currency:
            unit = "chaos"
        elif "exalt" in currency:
            unit = "exalted"
        elif "regal" in currency:
            unit = "regal"
        else:
            unit = currency
        return f"{amount_text} {unit}".strip()
    name = russian_currency_name(currency)
    if name.startswith("__") and name.endswith("__"):
        name = _FALLBACK_RU_CURRENCY.get(name.strip("_"), "")
    if name:
        return f"{amount_text} {name}"
    return f"{amount_text} {currency}".strip()


def _mod_line_text(value) -> str:
    if isinstance(value, str):
        return strip_trade_tags(value.strip())
    if isinstance(value, dict):
        for key in ("description", "text", "string", "line"):
            entry = value.get(key)
            if isinstance(entry, str) and entry.strip():
                return strip_trade_tags(entry.strip())
        return ""
    if isinstance(value, (list, tuple)):
        parts = [str(part).strip() for part in value if isinstance(part, str) and str(part).strip()]
        parts = [part for part in parts if part.lower() not in ("description", "name", "type", "value")]
        return strip_trade_tags(max(parts, key=len)) if parts else ""
    return strip_trade_tags(str(value or "").strip())


def _preview_data(item: dict, price: str, indexed: str, seller: str, language: str = "ru", mod_stats=None) -> dict:
    mods: list[dict] = []
    sections = (
        ("enchantMods", "enchant"),
        ("implicitMods", "implicit"),
        ("runeMods", "rune"),
        ("fracturedMods", "fractured"),
        ("desecratedMods", "desecrated"),
        ("explicitMods", "explicit"),
        ("craftedMods", "crafted"),
    )
    for key, kind in sections:
        values = item.get(key)
        if not isinstance(values, list):
            continue
        for line in values:
            text = _mod_line_text(line)
            if not text:
                continue
            if language == "ru" and mod_stats is not None:
                translated = mod_stats.translate(text, "en", "ru")
                if translated:
                    text = translated
            mods.append({"text": text, "type": kind})
    if item.get("corrupted"):
        mods.append({"text": "Осквернено", "type": "status"})
    if item.get("identified") is False:
        mods.append({"text": "Не опознано", "type": "status"})
    return {
        "name": str(item.get("name") or "").strip(),
        "base": str(item.get("typeLine") or item.get("baseType") or "").strip(),
        "rarity": str(item.get("rarity") or "").strip().lower(),
        "mods": mods,
        "price": price,
        "indexed": indexed,
        "seller": seller,
    }


def summarize_listings(listings, limit: int = 15, language: str = "ru", mod_stats=None) -> list[dict]:
    rows: list[dict] = []
    for listing in listings or []:
        if not isinstance(listing, dict):
            continue
        entry = listing.get("listing") if isinstance(listing.get("listing"), dict) else {}
        price = entry.get("price") if isinstance(entry.get("price"), dict) else {}
        price_text = _currency_label(price, language)
        item_info = listing.get("item") if isinstance(listing.get("item"), dict) else {}
        ilvl = item_info.get("ilvl")
        if ilvl is None:
            ilvl = entry.get("ilvl")
        account = entry.get("account") if isinstance(entry.get("account"), dict) else {}
        seller = account.get("name") or entry.get("accountName") or ""
        indexed = entry.get("indexed") or ""
        seller_text = str(seller or "—")
        currency_key = str(price.get("currency") or "").strip().lower()
        rows.append(
            {
                "price": price_text or "—",
                "currency": _CURRENCY_ALIASES.get(currency_key, currency_key),
                "ilvl": ilvl,
                "indexed": indexed,
                "seller": seller_text,
                "preview": _preview_data(
                    item_info,
                    price_text,
                    indexed,
                    seller_text,
                    language=language,
                    mod_stats=mod_stats,
                ),
            }
        )
        if len(rows) >= limit:
            break
    return rows


def fallback_unique_plans(item: Item, base_types, lang: str) -> list[QueryPlan]:
    plans: list[QueryPlan] = []
    seen: set[str] = set()

    def add(name: str, query: dict) -> None:
        key = json.dumps(query, sort_keys=True, ensure_ascii=False, default=str)
        if key in seen:
            return
        seen.add(key)
        plans.append(QueryPlan(name=name, query=query, matched=0, total_mods=len(item.mods)))

    if item.name:
        name = base_types.best_match(item.name, lang) if hasattr(base_types, "best_match") else None
        if name:
            add("unique_name", {"status": {"option": "online"}, "name": name})
    if item.base_type:
        base = base_types.best_match(item.base_type, lang) if hasattr(base_types, "best_match") else None
        base = base or (item.base_type if lang == "en" else None)
        if base:
            query: dict = {"status": {"option": "online"}, "type": base}
            query["filters"] = {"type_filters": {"filters": {"rarity": {"option": "unique"}}}}
            add("unique_base", query)
    return plans


@dataclass
class ModPriceResult:
    item: Item | None = None
    price_div: float | None = None
    min_div: float | None = None
    total: int = 0
    matched_mods: int = 0
    total_mods: int = 0
    plan: str = ""
    search_url: str = ""
    error: str = ""
    cached: bool = False
    listings: list = field(default_factory=list)


class ModPriceChecker:
    def __init__(
        self,
        config: dict | None = None,
        mod_stats: ModStats | None = None,
        base_types: BaseTypes | None = None,
        client: TradeClient | None = None,
        client_factory=None,
        clock=time.time,
        min_results: int = 3,
    ) -> None:
        self.config = dict(config or {})
        self.mod_stats = mod_stats or ModStats()
        self.base_types = base_types or BaseTypes()
        self._client = client
        self._client_factory = client_factory or (
            lambda league, poesessid: TradeClient(league=league, poesessid=poesessid)
        )
        self._clock = clock
        self.min_results = int(min_results)
        self._cache: dict[str, tuple[float, ModPriceResult]] = {}

    def _client_for(self, league: str) -> TradeClient:
        if self._client is None:
            self._client = self._client_factory(league, str(self.config.get("trade_poesessid") or ""))
        self._client.league = league
        return self._client

    def check(
        self,
        item_text: str,
        language: str = "ru",
        league: str = "",
        chaos_per_div: float = 0.0,
        exalted_per_div: float = 0.0,
        selected_stat_ids=None,
        stat_values=None,
        selected_filters=None,
        meta=None,
    ) -> ModPriceResult:
        item = parse_item_text(item_text)
        if item is None:
            return ModPriceResult(error="not_item")
        if isinstance(meta, dict):
            if meta.get("level") not in (None, ""):
                try:
                    item.item_level = int(meta.get("level"))
                except (TypeError, ValueError):
                    pass
            if meta.get("rarity"):
                item.rarity = str(meta.get("rarity")).lower()
            if "corrupted" in meta:
                item.corrupted = bool(meta.get("corrupted"))
        lang = "en" if str(language or "").lower().startswith("en") else "ru"
        total_mods = len(item.mods)
        plans = build_query_plans(
            item,
            self.mod_stats,
            self.base_types,
            lang,
            selected_stat_ids=selected_stat_ids,
            stat_values=stat_values,
            selected_filters=selected_filters,
            meta=meta,
        )
        if not plans and item.is_unique:
            plans = fallback_unique_plans(item, self.base_types, lang)
        if not plans:
            return ModPriceResult(item=item, total_mods=total_mods, error="unresolved_item")

        if selected_stat_ids is None:
            selection_token = "*"
        else:
            selection_token = ",".join(sorted(str(stat_id) for stat_id in selected_stat_ids))
        values_token = "*"
        if stat_values is not None:
            try:
                values_token = json.dumps(stat_values, sort_keys=True, ensure_ascii=False, default=str)
            except (TypeError, ValueError):
                values_token = str(stat_values)
        filters_token = "*"
        if selected_filters is not None:
            try:
                filters_token = json.dumps(selected_filters, sort_keys=True, ensure_ascii=False, default=str)
            except (TypeError, ValueError):
                filters_token = str(selected_filters)
        meta_token = "*"
        if meta is not None:
            try:
                meta_token = json.dumps(meta, sort_keys=True, ensure_ascii=False, default=str)
            except (TypeError, ValueError):
                meta_token = str(meta)
        cache_payload = f"{league}|{lang}|{item_text.strip()}|{selection_token}|{values_token}|{filters_token}|{meta_token}"
        key = hashlib.sha1(cache_payload.encode("utf-8")).hexdigest()
        try:
            ttl = max(0.0, float(self.config.get("trade_cache_minutes", 10) or 0) * 60.0)
        except (TypeError, ValueError):
            ttl = 600.0
        now = self._clock()
        cached = self._cache.get(key)
        if cached and ttl > 0 and now - cached[0] < ttl:
            result = replace(cached[1], cached=True, item=item)
            return result

        client = self._client_for(league)
        result = ModPriceResult(item=item, total_mods=total_mods)
        last_error = ""
        for plan in plans:
            found = client.search(plan.query)
            if not found:
                last_error = getattr(client, "last_error", "") or last_error
                if last_error.startswith("rate_limited"):
                    break
                continue
            try:
                total = int(found.get("total") or 0)
            except (TypeError, ValueError):
                total = 0
            ids = [entry for entry in (found.get("result") or []) if isinstance(entry, str)]
            search_id = str(found.get("id") or "")
            result.plan = plan.name
            result.matched_mods = plan.matched
            result.total = total
            result.search_url = search_url(league, search_id)
            last_error = ""
            if total > 0 and ids and search_id:
                listings = client.fetch(ids[:15], search_id)
                estimate = estimate_from_listings(listings, chaos_per_div, exalted_per_div)
                rows = summarize_listings(listings, language=lang, mod_stats=self.mod_stats)
                if rows:
                    result.listings = rows
                    if estimate:
                        result.price_div = estimate["median_div"]
                        result.min_div = estimate["min_div"]
                    break
        if result.price_div is None and last_error:
            result.error = last_error
        if result.price_div is not None or result.total > 0:
            self._cache[key] = (now, replace(result, item=None))
        return result
