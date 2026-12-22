from __future__ import annotations

import re
from dataclasses import dataclass, field

_SEPARATOR_RE = re.compile(r"^-{4,}$")
_RANGE_RE = re.compile(
    r"\(\s*[-+]?\d+(?:[.,]\d+)?\s*[—–\-]\s*[-+]?\d+(?:[.,]\d+)?\s*\)"
)
_NUMBER_RE = re.compile(r"[-+]?\d+(?:[.,]\d+)?")
_HEADER_RE = re.compile(r"^\{(.*)\}$")
_QUOTED_RE = re.compile(r'"([^"]*)"')
_TIER_RE = re.compile(r"(?:Tier|Уровень|Ранг)\s*:\s*(\d+)", re.IGNORECASE)
_ITEM_LEVEL_RE = re.compile(r"^(?:Item Level|Уровень предмета)\s*:\s*(\d+)\s*$", re.IGNORECASE)
_QUALITY_RE = re.compile(r"^(?:Quality|Качество)\s*:\s*([+-]?\d+)", re.IGNORECASE)
_TAG_SUFFIX_RE = re.compile(
    r"\s*\((?:implicit|enchant|crafted|fractured|desecrated|rune|sanctified|corrupted|неявное|зачарование|ремесленное|руна|рунический)\)\s*$",
    re.IGNORECASE,
)

_RARITY_PREFIXES = ("rarity:", "редкость:")
_CLASS_PREFIXES = ("item class:", "класс предмета:")

_RARITY_VALUES = {
    "normal": "normal",
    "обычный": "normal",
    "magic": "magic",
    "волшебный": "magic",
    "rare": "rare",
    "редкий": "rare",
    "unique": "unique",
    "уникальный": "unique",
    "уникум": "unique",
    "уникальное": "unique",
    "уникальное снаряжение": "unique",
    "currency": "currency",
    "валюта": "currency",
    "gem": "gem",
    "камень": "gem",
    "divination card": "divination",
    "гадальная карта": "divination",
    "quest item": "quest",
    "предмет задания": "quest",
}

_FLAG_LINES = frozenset(
    {
        "corrupted",
        "unidentified",
        "mirrored",
        "split",
        "sanctified",
        "fractured item",
        "foil unique",
        "unmodifiable",
        "twice corrupted",
        "double corrupted",
        "осквернено",
        "неопознано",
        "отражено",
        "освящено",
        "расколотый предмет",
        "неизменяемый",
        "дважды осквернено",
        "особый уникальный предмет",
    }
)

_META_PREFIXES = (
    "item class:",
    "rarity:",
    "quality:",
    "requirements:",
    "requires:",
    "level:",
    "item level:",
    "sockets:",
    "runes:",
    "rune sockets:",
    "rune base:",
    "stack size:",
    "physical damage:",
    "elemental damage:",
    "critical hit chance:",
    "attacks per second:",
    "armour:",
    "evasion rating:",
    "energy shield:",
    "spirit:",
    "block chance:",
    "runic ward:",
    "charm slots:",
    "radius:",
    "grants skill:",
    "reload speed:",
    "waystone",
    "trials:",
    "revives:",
    "pack size:",
    "magic monsters:",
    "rare monsters:",
    "drop chance:",
    "item quantity:",
    "item rarity:",
    "gold",
    "monster level:",
    "map tier:",
    "area level:",
    "class:",
    "класс предмета:",
    "редкость:",
    "качество:",
    "требования",
    "требуется:",
    "уровень:",
    "уровень предмета:",
    "гнезда:",
    "гнёзда:",
    "ячейки оберегов:",
    "размер стопки:",
    "физический урон:",
    "урон от стихий:",
    "урон от огня:",
    "урон от холода:",
    "урон от молнии:",
    "шанс крит. попадания:",
    "атак в секунду:",
    "броня:",
    "уклонение:",
    "энергетический щит:",
    "дух:",
    "шанс блока:",
    "радиус:",
    "дарует умение:",
    "время перезарядки:",
    "уровень путевого камня:",
    "доступно возрождений:",
    "размер групп монстров:",
    "волшебные монстры:",
    "редкие монстры:",
    "шанс выпадения путевого камня:",
    "редкость предметов:",
    "выпадение золота:",
    "число испытаний:",
    "примечание:",
    "труп уровень:",
    "уровень талисмана:",
)


@dataclass
class ItemMod:
    text: str
    values: list[float] = field(default_factory=list)
    kind: str = "explicit"
    affix: str = ""
    name: str = ""
    tier: int | None = None
    raw: str = ""


@dataclass
class Item:
    raw: str
    rarity: str = ""
    name: str = ""
    base_type: str = ""
    item_class: str = ""
    item_level: int | None = None
    quality: int | None = None
    corrupted: bool = False
    mods: list[ItemMod] = field(default_factory=list)

    @property
    def is_unique(self) -> bool:
        return self.rarity == "unique"

    @property
    def is_rare(self) -> bool:
        return self.rarity == "rare"

    def explicit_mods(self) -> list[ItemMod]:
        return [mod for mod in self.mods if mod.kind != "implicit"]


def parse_mod_line(line: str) -> tuple[str, list[float]]:
    cleaned = _TAG_SUFFIX_RE.sub("", str(line or "").strip())
    cleaned = _RANGE_RE.sub("", cleaned)
    cleaned = cleaned.replace("—", "-").replace("–", "-")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    values: list[float] = []
    for match in _NUMBER_RE.finditer(cleaned):
        raw = match.group(0).replace(",", ".")
        try:
            values.append(float(raw) if "." in raw else int(raw))
        except ValueError:
            continue
    return cleaned, values


def _is_meta_line(line: str) -> bool:
    low = line.strip().lower()
    if not low:
        return True
    if low in _FLAG_LINES:
        return True
    return low.startswith(_META_PREFIXES)


def _parse_header(line: str) -> dict | None:
    match = _HEADER_RE.match(line.strip())
    if not match:
        return None
    body = match.group(1).strip()
    low = body.lower()
    affix = ""
    kind = "explicit"
    if "implicit" in low or "собственн" in low or "неявн" in low:
        kind = "implicit"
    elif "desecrat" in low or "очерн" in low:
        kind = "desecrated"
    elif "fractur" in low or "раскол" in low:
        kind = "fractured"
    elif "enchant" in low or "зачаров" in low:
        kind = "enchant"
    elif "rune" in low or "рун" in low:
        kind = "rune"
    elif "craft" in low or "ремесл" in low:
        kind = "explicit"
    if "prefix" in low or "префикс" in low:
        affix = "prefix"
    elif "suffix" in low or "суффикс" in low:
        affix = "suffix"
    name_match = _QUOTED_RE.search(body)
    tier_match = _TIER_RE.search(body)
    return {
        "kind": kind,
        "affix": affix,
        "name": name_match.group(1) if name_match else "",
        "tier": int(tier_match.group(1)) if tier_match else None,
    }


def _make_mod(line: str, meta: dict | None = None) -> ItemMod | None:
    text = str(line or "").strip()
    if not text:
        return None
    kind = (meta or {}).get("kind") or "explicit"
    lower = text.lower()
    if lower.endswith("(implicit)"):
        kind = "implicit"
    elif lower.endswith("(enchant)"):
        kind = "enchant"
    elif lower.endswith("(rune)") or lower.endswith("(руна)"):
        kind = "rune"
    elif lower.endswith("(fractured)"):
        kind = "fractured"
    elif lower.endswith("(desecrated)"):
        kind = "desecrated"
    cleaned, values = parse_mod_line(text)
    if not cleaned:
        return None
    return ItemMod(
        text=cleaned,
        values=values,
        kind=kind,
        affix=(meta or {}).get("affix") or "",
        name=(meta or {}).get("name") or "",
        tier=(meta or {}).get("tier"),
        raw=text,
    )


def parse_item_text(text: str) -> Item | None:
    if not isinstance(text, str) or not text.strip():
        return None
    lines = [line.strip() for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    sections: list[list[str]] = [[]]
    for line in lines:
        if _SEPARATOR_RE.match(line):
            sections.append([])
        elif line:
            sections[-1].append(line)
    sections = [section for section in sections if section]
    if not sections:
        return None

    item = Item(raw=text)
    header_rest: list[str] = []
    for line in sections[0]:
        low = line.lower()
        if low.startswith(_RARITY_PREFIXES):
            value = line.split(":", 1)[1].strip().lower()
            rarity = _RARITY_VALUES.get(value, value)
            if rarity == value:
                for prefix, mapped in (
                    ("уникальн", "unique"),
                    ("уникум", "unique"),
                    ("редк", "rare"),
                    ("волшебн", "magic"),
                    ("магическ", "magic"),
                    ("обычн", "normal"),
                    ("валют", "currency"),
                    ("камень", "gem"),
                    ("гадальн", "divination"),
                    ("предмет задания", "quest"),
                ):
                    if value.startswith(prefix):
                        rarity = mapped
                        break
            item.rarity = rarity
        elif low.startswith(_CLASS_PREFIXES):
            item.item_class = line.split(":", 1)[1].strip()
        elif low.startswith(("rarity:", "редкость:")):
            continue
        else:
            header_rest.append(line)

    if not item.rarity:
        return None

    if len(header_rest) >= 2 and item.rarity in ("rare", "unique", "magic"):
        item.name, item.base_type = header_rest[0], header_rest[1]
    elif header_rest:
        item.base_type = header_rest[0]
        if item.rarity in ("rare", "unique", "magic"):
            item.name = header_rest[0]

    content_sections = sections[1:]
    if (
        item.rarity == "unique"
        and len(content_sections) >= 2
        and any(line.strip().startswith("{") for line in content_sections[-2])
        and not any(line.strip().startswith("{") for line in content_sections[-1])
    ):
        content_sections = content_sections[:-1]

    for section in content_sections:
        first = section[0].strip()
        if first.startswith("{"):
            pending: dict | None = None
            for line in section:
                header = _parse_header(line)
                if header is not None:
                    pending = header
                    continue
                if pending is not None:
                    mod = _make_mod(line, pending)
                    if mod is not None:
                        item.mods.append(mod)
                    pending = None
                    continue
                if line.lower() in _FLAG_LINES:
                    if "corrupt" in line.lower() or "оскверн" in line.lower():
                        item.corrupted = True
                    continue
                low = line.lower()
                if _is_meta_line(line):
                    level = _ITEM_LEVEL_RE.match(line)
                    if level:
                        item.item_level = int(level.group(1))
                    quality = _QUALITY_RE.match(line)
                    if quality:
                        item.quality = int(quality.group(1))
                    continue
                mod = _make_mod(line)
                if mod is not None:
                    item.mods.append(mod)
            continue

        if _is_meta_line(first):
            for line in section:
                low = line.lower()
                if low in _FLAG_LINES:
                    if "corrupt" in low or "оскверн" in low:
                        item.corrupted = True
                    continue
                level = _ITEM_LEVEL_RE.match(line)
                if level:
                    item.item_level = int(level.group(1))
                quality = _QUALITY_RE.match(line)
                if quality:
                    item.quality = int(quality.group(1))
            continue

        for line in section:
            low = line.lower()
            if low in _FLAG_LINES:
                if "corrupt" in low or "оскверн" in low:
                    item.corrupted = True
                continue
            if _is_meta_line(line):
                level = _ITEM_LEVEL_RE.match(line)
                if level:
                    item.item_level = int(level.group(1))
                quality = _QUALITY_RE.match(line)
                if quality:
                    item.quality = int(quality.group(1))
                continue
            mod = _make_mod(line)
            if mod is not None:
                item.mods.append(mod)
    return item
