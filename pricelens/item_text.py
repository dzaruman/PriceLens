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
_USES_RE = re.compile(
    r"(?:(?:осталось\s+зарядов|осталось\s+использований)\s*[-–—:]?\s*(\d+)|(\d+)\s+uses?\s+remaining)",
    re.IGNORECASE,
)
_QUALITY_RE = re.compile(r"^(?:Quality|Качество)\s*:\s*([+-]?\d+)", re.IGNORECASE)
_TAG_SUFFIX_RE = re.compile(
    r"\s*\((?:implicit|enchant|crafted|fractured|desecrated|rune|sanctified|corrupted|неявное|зачарование|ремесленное|руна|рунический)\)\s*$",
    re.IGNORECASE,
)

_DAMAGE_RANGE_RE = re.compile(
    r"(\d+(?:[.,]\d+)?)\s*[—–\-]\s*(\d+(?:[.,]\d+)?)"
)
_APS_RE = re.compile(r"(\d+(?:[.,]\d+)?)")
_WEAPON_PHYSICAL_PREFIXES = ("physical damage:", "физический урон:")
_WEAPON_ELEMENTAL_PREFIXES = (
    "elemental damage:",
    "урон от стихий:",
    "урон от огня:",
    "урон от холода:",
    "урон от молнии:",
    "урон от хаоса:",
    "chaos damage:",
    "хаотический урон:",
)
_WEAPON_APS_PREFIXES = ("attacks per second:", "атак в секунду:")
_WEAPON_CRIT_PREFIXES = ("critical hit chance:", "шанс крит. попадания:")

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
    "waystone:",
    "waystone tier:",
    "waystone drop chance:",
    "trials:",
    "revives:",
    "pack size:",
    "magic monsters:",
    "rare monsters:",
    "drop chance:",
    "item quantity:",
    "item rarity:",
    "gold:",
    "monster level:",
    "map tier:",
    "area level:",
    "уровень области:",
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
    "вы не можете использовать этот предмет",
    "you cannot use this item",
    "можно использовать в личной машине картоходца",
    "can be used in your personal map device",
    "can be used in the map device",
)


@dataclass
class ModLine:
    text: str
    values: list[float] = field(default_factory=list)
    raw: str = ""
    kind: str = ""


@dataclass
class ItemMod:
    text: str
    values: list[float] = field(default_factory=list)
    kind: str = "explicit"
    affix: str = ""
    name: str = ""
    tier: int | None = None
    raw: str = ""
    lines: list[ModLine] = field(default_factory=list)

    def stat_lines(self) -> list[ModLine]:
        if self.lines:
            return list(self.lines)
        return [ModLine(text=self.text, values=list(self.values), raw=self.raw, kind=self.kind)]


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
    physical_damage: tuple[float, float] | None = None
    elemental_damages: list[tuple[float, float]] = field(default_factory=list)
    chaos_damage: tuple[float, float] | None = None
    attacks_per_second: float | None = None
    crit_chance: float | None = None
    # Количество оставшихся зарядов/использований плитки («Осталось зарядов - 10»).
    uses_remaining: int | None = None
    # True, пока в тексте предмета нет строки «Неопознано» / «Unidentified».
    identified: bool = True

    @property
    def is_unique(self) -> bool:
        return self.rarity == "unique"

    @property
    def is_rare(self) -> bool:
        return self.rarity == "rare"

    @property
    def is_weapon(self) -> bool:
        return bool(
            self.attacks_per_second
            and (self.physical_damage or self.elemental_damages or self.chaos_damage)
        )

    def weapon_dps(self) -> dict | None:
        """Расчётный ДПС оружия: общий, физический и стихийный."""
        aps = self.attacks_per_second
        if not aps or aps <= 0 or not self.is_weapon:
            return None

        def average(pair: tuple[float, float]) -> float:
            return (pair[0] + pair[1]) / 2.0

        physical = average(self.physical_damage) * aps if self.physical_damage else 0.0
        elemental = sum(average(pair) for pair in self.elemental_damages) * aps
        chaos = average(self.chaos_damage) * aps if self.chaos_damage else 0.0
        total = physical + elemental + chaos
        return {
            "dps": round(total, 2),
            "pdps": round(physical, 2),
            "edps": round(elemental, 2),
        }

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


def parse_uses_line(line: str) -> int | None:
    """Количество оставшихся зарядов плитки из строки «Осталось зарядов - 10» / «10 uses remaining»."""
    match = _USES_RE.search(str(line or ""))
    if not match:
        return None
    raw = match.group(1) or match.group(2)
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return None
    return value if value >= 0 else None


def _apply_flag(item: Item, line: str) -> None:
    """Учитывает строку-флаг предмета («Осквернено», «Неопознано» / «Unidentified»)."""
    low = str(line or "").strip().lower()
    if "corrupt" in low or "оскверн" in low:
        item.corrupted = True
    elif low in ("unidentified", "неопознано"):
        item.identified = False


def _is_meta_line(line: str) -> bool:
    low = line.strip().lower()
    if not low:
        return True
    if low in _FLAG_LINES:
        return True
    if low.startswith("связаны") or low.startswith("связанное"):
        return True
    if low.rstrip(":").strip() in ("связано", "bonded"):
        return True
    return low.startswith(_META_PREFIXES)


def _parse_range(text: str) -> tuple[float, float] | None:
    match = _DAMAGE_RANGE_RE.search(str(text or ""))
    if not match:
        return None
    try:
        low = float(match.group(1).replace(",", "."))
        high = float(match.group(2).replace(",", "."))
    except ValueError:
        return None
    return low, high


def _parse_weapon_line(item: Item, line: str) -> None:
    low = line.strip().lower()
    if not low:
        return
    if low.startswith(_WEAPON_PHYSICAL_PREFIXES):
        value = line.split(":", 1)[1] if ":" in line else line
        rng = _parse_range(value)
        if rng is not None:
            item.physical_damage = rng
    elif low.startswith(_WEAPON_ELEMENTAL_PREFIXES):
        value = line.split(":", 1)[1] if ":" in line else line
        if low.startswith(("урон от хаоса:", "chaos damage:", "хаотический урон:")):
            rng = _parse_range(value)
            if rng is not None:
                item.chaos_damage = rng
            return
        for match in _DAMAGE_RANGE_RE.finditer(value):
            rng = _parse_range(match.group(0))
            if rng is not None:
                item.elemental_damages.append(rng)
    elif low.startswith(_WEAPON_APS_PREFIXES):
        value = line.split(":", 1)[1] if ":" in line else line
        match = _APS_RE.search(value)
        if match:
            try:
                item.attacks_per_second = float(match.group(1).replace(",", "."))
            except ValueError:
                pass
    elif low.startswith(_WEAPON_CRIT_PREFIXES):
        value = line.split(":", 1)[1] if ":" in line else line
        match = _APS_RE.search(value)
        if match:
            try:
                item.crit_chance = float(match.group(1).replace(",", "."))
            except ValueError:
                pass


def _consume_meta_line(item: Item, line: str) -> None:
    uses = parse_uses_line(line)
    if uses is not None:
        item.uses_remaining = uses
        return
    level = _ITEM_LEVEL_RE.match(line)
    if level:
        item.item_level = int(level.group(1))
        return
    quality = _QUALITY_RE.match(line)
    if quality:
        item.quality = int(quality.group(1))
        return
    _parse_weapon_line(item, line)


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


def _make_mod_group(lines: list[str], meta: dict | None = None) -> ItemMod | None:
    members: list[ItemMod] = []
    for line in lines:
        member = _make_mod(line, meta)
        if member is not None:
            members.append(member)
    if not members:
        return None
    first = members[0]
    first.lines = [
        ModLine(text=member.text, values=list(member.values), raw=member.raw, kind=member.kind)
        for member in members
    ]
    return first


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
        elif _is_meta_line(line):
            continue
        else:
            header_rest.append(line)

    if not item.rarity:
        return None

    content_sections = sections[1:]
    if (
        item.rarity in ("rare", "unique", "magic")
        and len(header_rest) == 0
        and content_sections
    ):
        candidate = content_sections[0]
        if 1 <= len(candidate) <= 2 and all(
            not _is_meta_line(line) and not line.strip().startswith("{") for line in candidate
        ):
            header_rest.extend(candidate)
            content_sections = content_sections[1:]

    if len(header_rest) >= 2 and item.rarity in ("rare", "unique", "magic"):
        item.name, item.base_type = header_rest[0], header_rest[1]
    elif header_rest:
        item.base_type = header_rest[0]
        if item.rarity in ("rare", "unique", "magic"):
            item.name = header_rest[0]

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
            group_lines: list[str] = []

            def flush_group() -> None:
                nonlocal group_lines
                if group_lines:
                    mod = _make_mod_group(group_lines, pending)
                    if mod is not None:
                        item.mods.append(mod)
                group_lines = []

            for line in section:
                header = _parse_header(line)
                if header is not None:
                    flush_group()
                    pending = header
                    continue
                if pending is not None:
                    if line.lower() in _FLAG_LINES or _is_meta_line(line):
                        flush_group()
                        pending = None
                    else:
                        group_lines.append(line)
                        continue
                if line.lower() in _FLAG_LINES:
                    _apply_flag(item, line)
                    continue
                low = line.lower()
                if _is_meta_line(line):
                    _consume_meta_line(item, line)
                    continue
                mod = _make_mod(line)
                if mod is not None:
                    item.mods.append(mod)
            flush_group()
            continue

        if _is_meta_line(first):
            for line in section:
                low = line.lower()
                if low in _FLAG_LINES:
                    _apply_flag(item, line)
                    continue
                if _is_meta_line(line):
                    _consume_meta_line(item, line)
                    continue
                mod = _make_mod(line)
                if mod is not None:
                    item.mods.append(mod)
            continue

        for line in section:
            low = line.lower()
            if low in _FLAG_LINES:
                _apply_flag(item, line)
                continue
            if _is_meta_line(line):
                _consume_meta_line(item, line)
                continue
            mod = _make_mod(line)
            if mod is not None:
                item.mods.append(mod)
    for mod in item.mods:
        for line in mod.stat_lines():
            uses = parse_uses_line(line.text)
            if uses is None and line.raw:
                uses = parse_uses_line(line.raw)
            if uses is not None:
                item.uses_remaining = uses
                break
        if item.uses_remaining is not None:
            break
    return item
