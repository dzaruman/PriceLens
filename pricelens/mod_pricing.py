from __future__ import annotations

import hashlib
import json
import math
import re
import sys
import time
from dataclasses import dataclass, field, replace
from pathlib import Path

from pricelens.item_text import Item, parse_item_text, parse_uses_line
from pricelens.mod_stats import BaseTypes, ModStats, strip_trade_tags
from pricelens.price_estimate import estimate_from_listings
from pricelens.trade_client import TradeClient, resolve_site_host, resolve_trade_host, search_url
from pricelens.trade_query import QueryPlan, build_query_plans, resolve_category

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


_PROPERTY_TAG_RE = re.compile(r"\[(?:[^\]|]*\|)?([^\]]+)\]")
_DAMAGE_RANGE_RE = re.compile(r"(-?\d+(?:[.,]\d+)?)\s*[-–—]\s*(-?\d+(?:[.,]\d+)?)")


def _plain_property_name(name) -> str:
    text = _PROPERTY_TAG_RE.sub(lambda match: match.group(1), str(name or ""))
    return " ".join(text.lower().split())


def _property_text_map(item: dict) -> dict[str, str]:
    result: dict[str, str] = {}
    properties = item.get("properties") if isinstance(item.get("properties"), list) else []
    for prop in properties:
        if not isinstance(prop, dict):
            continue
        name = _plain_property_name(prop.get("name"))
        if not name or name in result:
            continue
        values = prop.get("values")
        text = ""
        if isinstance(values, list) and values:
            first = values[0]
            if isinstance(first, (list, tuple)) and first:
                text = str(first[0] or "").strip()
            elif first is not None:
                text = str(first).strip()
        if text:
            result[name] = text
    return result


def _to_number(value) -> float | None:
    text = str(value or "").replace("%", "").replace(",", ".").strip()
    if not text:
        return None
    try:
        number = float(text)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _fmt_stat(value, decimals: int = 1) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return ""
    if not math.isfinite(number):
        return ""
    if abs(number - round(number)) < 1e-9:
        return str(int(round(number)))
    return f"{number:.{decimals}f}".rstrip("0").rstrip(".")


def _preview_stats(item: dict, language: str = "ru") -> list[dict]:
    """Характеристики лота с учётом улучшений: броня/уклонение/щит и ДПС/скорость атаки."""
    lang = "en" if str(language or "").lower().startswith("en") else "ru"
    extended = item.get("extended") if isinstance(item.get("extended"), dict) else {}
    props = _property_text_map(item)

    def ext_num(key: str) -> float | None:
        value = extended.get(key)
        if isinstance(value, bool):
            return None
        if isinstance(value, (int, float)):
            number = float(value)
            if math.isfinite(number) and number > 0:
                return number
        return None

    defense_values: dict[str, float] = {}
    for key, prop_name in (("ar", "armour"), ("ev", "evasion rating"), ("es", "energy shield"), ("ward", "ward")):
        value = ext_num(key)
        if value is None and prop_name in props:
            parsed = _to_number(props.get(prop_name))
            if parsed is not None and parsed > 0:
                value = parsed
        if value is not None:
            defense_values[key] = value

    aps_text = props.get("attacks per second", "")
    crit_text = props.get("critical hit chance", "") or props.get("critical strike chance", "")
    dps_value = ext_num("dps")
    pdps_value = ext_num("pdps")
    edps_value = ext_num("edps")

    if dps_value is None and pdps_value is None and edps_value is None and aps_text:
        aps_value = _to_number(aps_text)
        if aps_value and aps_value > 0:
            def avg_range(name: str) -> float:
                raw = str(props.get(name, "")).replace(",", ".")
                match = _DAMAGE_RANGE_RE.search(raw)
                if match:
                    return (float(match.group(1)) + float(match.group(2))) / 2.0
                single = _to_number(raw)
                return single or 0.0

            physical = avg_range("physical damage") * aps_value
            elemental = sum(
                avg_range(name) for name in ("fire damage", "cold damage", "lightning damage")
            ) * aps_value
            chaos = avg_range("chaos damage") * aps_value
            if physical > 0:
                pdps_value = physical
            if elemental > 0:
                edps_value = elemental
            total = physical + elemental + chaos
            if total > 0:
                dps_value = total

    if not aps_text:
        aps_ext = ext_num("aps")
        if aps_ext is not None:
            aps_text = _fmt_stat(aps_ext, 2)
    if not crit_text:
        crit_ext = ext_num("crit")
        if crit_ext is not None:
            crit_text = f"{_fmt_stat(crit_ext, 2)}%"

    stats: list[dict] = []

    def add(key: str, ru_label: str, en_label: str, value: str) -> None:
        text_value = str(value or "").strip()
        if text_value:
            stats.append({"key": key, "label": ru_label if lang == "ru" else en_label, "value": text_value})

    for key, ru_label, en_label in (
        ("ar", "Броня", "Armour"),
        ("ev", "Уклонение", "Evasion Rating"),
        ("es", "Энергетический щит", "Energy Shield"),
        ("ward", "Оберег", "Ward"),
    ):
        value = defense_values.get(key)
        if value is not None:
            add(key, ru_label, en_label, _fmt_stat(value))
    if dps_value is not None:
        add("dps", "ДПС", "DPS", _fmt_stat(dps_value, 1))
    if pdps_value is not None:
        add("pdps", "Физ. ДПС", "Phys. DPS", _fmt_stat(pdps_value, 1))
    if edps_value is not None:
        add("edps", "Стих. ДПС", "Elem. DPS", _fmt_stat(edps_value, 1))
    if aps_text:
        add("aps", "Скорость атаки", "Attacks per Second", aps_text)
    if crit_text:
        add("crit", "Шанс крит. попадания", "Critical Hit Chance", crit_text)
    uses_remaining = None
    for mod_key in (
        "implicitMods",
        "explicitMods",
        "enchantMods",
        "runeMods",
        "fracturedMods",
        "desecratedMods",
        "craftedMods",
    ):
        values = item.get(mod_key)
        if not isinstance(values, list):
            continue
        for value in values:
            parsed_uses = parse_uses_line(_mod_line_text(value))
            if parsed_uses is not None:
                uses_remaining = parsed_uses
                break
        if uses_remaining is not None:
            break
    if uses_remaining is not None:
        add("uses", "Заряды", "Uses remaining", str(uses_remaining))
    return stats


def _is_linked_label_line(text: str) -> bool:
    """Строка «Связаны» / «Связаны: …» / «Bonded:» — игнорируется в свойствах лота."""
    value = str(text or "").strip().lower()
    if value.startswith("связаны"):
        return True
    return value.rstrip(":").strip() in ("связанное", "связано", "bonded")


def _preview_sockets(item: dict) -> list[dict]:
    """Гнёзда предмета из trade2: заполненные определяются по socketedItems[].socket."""
    raw_sockets = item.get("sockets")
    if not isinstance(raw_sockets, list):
        return []
    occupied: set[int] = set()
    socketed = item.get("socketedItems")
    if isinstance(socketed, list):
        for index, entry in enumerate(socketed):
            if not isinstance(entry, dict):
                continue
            sock = entry.get("socket")
            if isinstance(sock, int) and not isinstance(sock, bool):
                occupied.add(sock)
            else:
                occupied.add(index)
    result: list[dict] = []
    for index, socket in enumerate(raw_sockets):
        if isinstance(socket, dict):
            group = socket.get("group", index)
            socket_type = str(socket.get("type") or "rune")
            filled = bool(socket.get("filled")) if "filled" in socket else index in occupied
        else:
            group = index
            socket_type = "rune"
            filled = index in occupied
        result.append({"group": group, "type": socket_type, "filled": bool(filled)})
    return result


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
            # В описании мода trade2 могут быть переносы строк (например, у плиток:
            # «Добавляет ... на карту\nОсталось зарядов - 10»). Разбиваем на отдельные
            # строки, чтобы превью считало высоту и строки не наезжали друг на друга.
            parts = [part.strip() for part in text.replace("\r\n", "\n").replace("\r", "\n").split("\n") if part.strip()]
            for part in parts:
                if _is_linked_label_line(part):
                    continue
                if language == "ru" and mod_stats is not None:
                    translated = mod_stats.translate(part, "en", "ru")
                    if translated:
                        part = translated
                mods.append({"text": part, "type": kind})
    if item.get("corrupted"):
        mods.append({"text": "Осквернено", "type": "status"})
    if item.get("identified") is False:
        mods.append({"text": "Не опознано", "type": "status"})
    return {
        "name": str(item.get("name") or "").strip(),
        "base": str(item.get("typeLine") or item.get("baseType") or "").strip(),
        "rarity": str(item.get("rarity") or "").strip().lower(),
        "mods": mods,
        "stats": _preview_stats(item, language),
        "sockets": _preview_sockets(item),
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
        listing_id = str(listing.get("id") or item_info.get("id") or "").strip()
        rows.append(
            {
                "price": price_text or "—",
                "currency": _CURRENCY_ALIASES.get(currency_key, currency_key),
                "ilvl": ilvl,
                "indexed": indexed,
                "seller": seller_text,
                "listing_id": listing_id,
                "instant": entry.get("fee") is not None,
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
    partial: bool = False
    listings: list = field(default_factory=list)
    search_id: str = ""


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
        self._client_factory = client_factory or (lambda league: TradeClient(league=league))
        self._clock = clock
        self.min_results = int(min_results)
        self._cache: dict[str, tuple[float, ModPriceResult]] = {}

    def _client_for(self, league: str) -> TradeClient:
        if self._client is None:
            self._client = self._client_factory(league)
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
        on_progress=None,
        fetch_limit: int = 20,
        summary_limit: int = 15,
    ) -> ModPriceResult:
        item = parse_item_text(item_text)
        if item is None:
            return ModPriceResult(error="not_item")
        if isinstance(meta, dict):
            # Уровень предмета у плиток не учитывается: на trade2 ilvl плитки ничего не решает.
            is_tablet_meta = (
                bool(meta.get("tablet"))
                or item.uses_remaining is not None
                or resolve_category(item) == "map.tablet"
            )
            if not is_tablet_meta and meta.get("level") not in (None, ""):
                try:
                    item.item_level = int(meta.get("level"))
                except (TypeError, ValueError):
                    pass
            if meta.get("rarity"):
                item.rarity = str(meta.get("rarity")).lower()
            if "corrupted" in meta:
                item.corrupted = bool(meta.get("corrupted"))
            if "identified" in meta:
                item.identified = bool(meta.get("identified"))
            elif "unidentified" in meta:
                item.identified = not bool(meta.get("unidentified"))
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
        # Язык игры определяет базу trade2: ru — русская, en — английская.
        trade_host = resolve_trade_host(self.config.get("trade_site", "auto"), lang)
        cache_payload = f"{league}|{trade_host}|{lang}|{item_text.strip()}|{selection_token}|{values_token}|{filters_token}|{meta_token}"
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
        if isinstance(client, TradeClient):
            client.trade_host = trade_host
            client.fetch_host = resolve_site_host(lang)
        result = ModPriceResult(item=item, total_mods=total_mods)
        last_error = ""

        def emit_progress(current: ModPriceResult) -> None:
            if on_progress is None:
                return
            try:
                on_progress(replace(current, partial=True, item=None))
            except Exception:
                pass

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
            result.search_url = search_url(league, search_id, language=lang)
            result.search_id = search_id
            last_error = ""
            if total > 0 and ids and search_id:
                emit_progress(result)
                chunks: dict[int, list[dict]] = {}

                def on_chunk(index, rows, _total_chunks, base=result):
                    chunks[index] = list(rows or [])
                    combined: list[dict] = []
                    for key_index in sorted(chunks):
                        combined.extend(chunks[key_index])
                    partial = replace(base, item=None)
                    partial.listings = summarize_listings(
                        combined, limit=summary_limit, language=lang, mod_stats=self.mod_stats
                    )
                    estimate_partial = estimate_from_listings(combined, chaos_per_div, exalted_per_div)
                    if estimate_partial:
                        partial.price_div = estimate_partial["median_div"]
                        partial.min_div = estimate_partial["min_div"]
                    emit_progress(partial)

                try:
                    limit = max(1, int(fetch_limit or 20))
                except (TypeError, ValueError):
                    limit = 20
                try:
                    listings = client.fetch(ids[:limit], search_id, concurrent=True, on_chunk=on_chunk)
                except TypeError:
                    listings = client.fetch(ids[:limit], search_id)
                estimate = estimate_from_listings(listings, chaos_per_div, exalted_per_div)
                rows = summarize_listings(
                    listings, limit=summary_limit, language=lang, mod_stats=self.mod_stats
                )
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
