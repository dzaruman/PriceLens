"""Уникальные предметы, выпадающие в Испытании Хаоса и Испытании Сехем.

Используется для отдельного окна с ценами poe.ninja, которое показывается при
проверке цены «Начертанного Ультиматума» (вход в Испытание Хаоса) и
«Барии джинна» (вход в Испытание Сехем).
"""

from __future__ import annotations

from dataclasses import dataclass

from pricelens.dictionary import normalize

TRIAL_CHAOS = "chaos"
TRIAL_SEKHEMAS = "sekhemas"

# Категории stash item overview poe.ninja, в которых лежат нужные уникальные предметы.
UNIQUE_PRICE_CATEGORIES = (
    "UniqueArmours",
    "UniqueAccessories",
    "UniqueJewels",
    "UniqueSanctumRelics",
)

_TRIAL_TITLES = {
    TRIAL_CHAOS: ("Испытание Хаоса — уникальные предметы", "Trial of Chaos — unique items"),
    TRIAL_SEKHEMAS: ("Испытание Сехем — уникальные предметы", "Trial of the Sekhemas — unique items"),
}


@dataclass(frozen=True)
class TrialUnique:
    group_ru: str
    group_en: str
    name_ru: str
    name_en: str
    base_ru: str
    base_en: str
    price_category: str


_GROUP_ITEMS_RU = "Уникальные предметы"
_GROUP_ITEMS_EN = "Unique items"
_GROUP_RELICS_RU = "Уникальные реликвии"
_GROUP_RELICS_EN = "Unique relics"

_TRIAL_UNIQUES: dict[str, tuple[TrialUnique, ...]] = {
    TRIAL_CHAOS: (
        TrialUnique(
            _GROUP_ITEMS_RU, _GROUP_ITEMS_EN,
            "Взгляд хаоса", "Glimpse of Chaos",
            "Племенная маска", "Tribal Mask",
            "UniqueArmours",
        ),
        TrialUnique(
            _GROUP_ITEMS_RU, _GROUP_ITEMS_EN,
            "Кузня ненависти", "Hateforge",
            "Литые рукавицы", "Moulded Mitts",
            "UniqueArmours",
        ),
        TrialUnique(
            _GROUP_ITEMS_RU, _GROUP_ITEMS_EN,
            "Махинации Махушотля", "Mahuxotl's Machination",
            "Гербовый щит знамения", "Omen Crest Shield",
            "UniqueArmours",
        ),
        TrialUnique(
            _GROUP_ITEMS_RU, _GROUP_ITEMS_EN,
            "Былой блеск", "The Adorned",
            "Алмаз", "Diamond",
            "UniqueJewels",
        ),
        TrialUnique(
            _GROUP_ITEMS_RU, _GROUP_ITEMS_EN,
            "Зарождение Зерфи", "Zerphi's Genesis",
            "Тяжёлый ремень", "Heavy Belt",
            "UniqueAccessories",
        ),
    ),
    TRIAL_SEKHEMAS: (
        TrialUnique(
            _GROUP_ITEMS_RU, _GROUP_ITEMS_EN,
            "Темпоралис", "Temporalis",
            "Шёлковое платье", "Silk Robe",
            "UniqueArmours",
        ),
        TrialUnique(
            _GROUP_ITEMS_RU, _GROUP_ITEMS_EN,
            "Образ песчаной бури", "Sandstorm Visage",
            "Цепная тиара", "Chain Tiara",
            "UniqueArmours",
        ),
        TrialUnique(
            _GROUP_ITEMS_RU, _GROUP_ITEMS_EN,
            "Противление тьме", "Against the Darkness",
            "Утерянный алмаз", "Time-Lost Diamond",
            "UniqueJewels",
        ),
        TrialUnique(
            _GROUP_ITEMS_RU, _GROUP_ITEMS_EN,
            "Решимость Сафрина", "Safrin's Resolve",
            "Кольцо", "Ring",
            "UniqueAccessories",
        ),
        TrialUnique(
            _GROUP_ITEMS_RU, _GROUP_ITEMS_EN,
            "Путь Эштеры", "Eshtera's Path",
            "Кольцо", "Ring",
            "UniqueAccessories",
        ),
        TrialUnique(
            _GROUP_ITEMS_RU, _GROUP_ITEMS_EN,
            "Долгожительство Заиды", "Zaida's Longevity",
            "Кольцо", "Ring",
            "UniqueAccessories",
        ),
        TrialUnique(
            _GROUP_ITEMS_RU, _GROUP_ITEMS_EN,
            "Великий образ", "Grand Spectrum",
            "Рубин", "Ruby",
            "UniqueJewels",
        ),
        TrialUnique(
            _GROUP_ITEMS_RU, _GROUP_ITEMS_EN,
            "Великий образ", "Grand Spectrum",
            "Изумруд", "Emerald",
            "UniqueJewels",
        ),
        TrialUnique(
            _GROUP_ITEMS_RU, _GROUP_ITEMS_EN,
            "Великий образ", "Grand Spectrum",
            "Сапфир", "Sapphire",
            "UniqueJewels",
        ),
        TrialUnique(
            _GROUP_RELICS_RU, _GROUP_RELICS_EN,
            "Последнее пламя", "The Last Flame",
            "Курительница", "Incense Relic",
            "UniqueSanctumRelics",
        ),
        TrialUnique(
            _GROUP_RELICS_RU, _GROUP_RELICS_EN,
            "Сменяющиеся сезоны", "The Changing Seasons",
            "Печать", "Seal Relic",
            "UniqueSanctumRelics",
        ),
        TrialUnique(
            _GROUP_RELICS_RU, _GROUP_RELICS_EN,
            "Отчаянный союз", "The Desperate Alliance",
            "Ваза", "Vase Relic",
            "UniqueSanctumRelics",
        ),
        TrialUnique(
            _GROUP_RELICS_RU, _GROUP_RELICS_EN,
            "Бремя лидерства", "The Burden of Leadership",
            "Гобелен", "Tapestry Relic",
            "UniqueSanctumRelics",
        ),
        TrialUnique(
            _GROUP_RELICS_RU, _GROUP_RELICS_EN,
            "Вытяжка миротворца", "The Peacemaker's Draught",
            "Амфора", "Amphora Relic",
            "UniqueSanctumRelics",
        ),
    ),
}

_TRIAL_BY_NAME: dict[str, str] = {}
for _trial, _names in (
    (TRIAL_CHAOS, ("Начертанный Ультиматум", "Inscribed Ultimatum")),
    (TRIAL_SEKHEMAS, ("Бария джинна", "Барии джинна", "Djinn Barya")),
):
    for _name in _names:
        _key = normalize(_name)
        if _key:
            _TRIAL_BY_NAME[_key] = _trial

_TRIAL_BY_SLUG = {
    "inscribed-ultimatum": TRIAL_CHAOS,
    "djinn-barya": TRIAL_SEKHEMAS,
}


def trial_uniques(trial: str | None) -> tuple[TrialUnique, ...]:
    return _TRIAL_UNIQUES.get(str(trial or ""), ())


def trial_title(trial: str | None, language: str = "ru") -> str:
    pair = _TRIAL_TITLES.get(str(trial or ""))
    if not pair:
        return ""
    return pair[1] if str(language or "").lower().startswith("en") else pair[0]


def trial_for_item_id(item_id: str | None) -> str | None:
    """Испытание по id базы из словаря: base-inscribed-ultimatum / base-djinn-barya."""
    key = str(item_id or "").strip().lower()
    if not key:
        return None
    if key.startswith("base-"):
        key = key[5:]
    return _TRIAL_BY_SLUG.get(key)


def trial_for_item(item) -> str | None:
    """Испытание по разобранному тексту предмета (база или название)."""
    if item is None:
        return None
    for text in (getattr(item, "base_type", ""), getattr(item, "name", "")):
        key = normalize(str(text or ""))
        if key in _TRIAL_BY_NAME:
            return _TRIAL_BY_NAME[key]
    return None


def _as_price(value) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        price = float(value)
    except (TypeError, ValueError):
        return None
    return price if price > 0 else None


def _price_index(snapshot: dict | None) -> dict[tuple[str, str], dict]:
    items = snapshot.get("items") if isinstance(snapshot, dict) else None
    index: dict[tuple[str, str], dict] = {}
    if not isinstance(items, dict):
        return index
    for item in items.values():
        if not isinstance(item, dict):
            continue
        name = str(item.get("name_en") or "").strip().lower()
        base = str(item.get("base_type") or "").strip().lower()
        if not name or not base:
            continue
        price = _as_price(item.get("price_div"))
        if price is None:
            continue
        key = (name, base)
        candidate = dict(item, price_div=price)
        existing = index.get(key)
        if existing is None:
            index[key] = candidate
            continue
        # Предпочитаем обычный (не осквернённый) вариант, затем более дешёвый.
        existing_corrupted = bool(existing.get("corrupted"))
        candidate_corrupted = bool(candidate.get("corrupted"))
        if existing_corrupted and not candidate_corrupted:
            index[key] = candidate
        elif existing_corrupted == candidate_corrupted and candidate["price_div"] < existing["price_div"]:
            index[key] = candidate
    return index


def trial_rows(
    trial: str | None,
    snapshot: dict | None = None,
    language: str = "ru",
    format_price_fn=None,
) -> list[dict]:
    """Строки окна для испытания: название, база, цена (если есть в снимке poe.ninja)."""
    lang_en = str(language or "").lower().startswith("en")
    prices = _price_index(snapshot)
    rows: list[dict] = []
    for entry in trial_uniques(trial):
        item = prices.get((entry.name_en.lower(), entry.base_en.lower()))
        price_div = item.get("price_div") if isinstance(item, dict) else None
        price_text = ""
        if price_div is not None and format_price_fn is not None:
            try:
                price_text = str(format_price_fn(price_div) or "")
            except Exception:
                price_text = ""
        rows.append(
            {
                "group": entry.group_en if lang_en else entry.group_ru,
                "name": entry.name_en if lang_en else entry.name_ru,
                "name_en": entry.name_en,
                "base": entry.base_en if lang_en else entry.base_ru,
                "base_en": entry.base_en,
                "price_div": price_div,
                "price": price_text,
                "found": price_div is not None,
            }
        )
    return rows
