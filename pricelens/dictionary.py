import difflib
import html as html_mod
import json
import re
from pathlib import Path

_TAG_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.S | re.I)
_CYRILLIC_RE = re.compile("[А-Яа-яЁё]")
_CJK_RE = re.compile("[\u4e00-\u9fff]")


def normalize(text: str) -> str:
    if not text:
        return ""
    cleaned = re.sub(r"[^\w\s]", " ", text.lower().replace("ё", "е").replace("\xa0", " "))
    return " ".join(cleaned.split())


def extract_title(html: str) -> str | None:
    if not html:
        return None
    match = _TAG_RE.search(html)
    if not match:
        return None
    title = html_mod.unescape(match.group(1))
    title = title.split(" - PoE2DB")[0].strip()
    if not title or not _CYRILLIC_RE.search(title):
        return None
    return title


def extract_title_zh(html: str) -> str | None:
    if not html:
        return None
    match = _TAG_RE.search(html)
    if not match:
        return None
    title = html_mod.unescape(match.group(1))
    title = re.split(r"\s+-\s+", title, maxsplit=1)[0].strip()
    if not title or not _CJK_RE.search(title):
        return None
    return title


class Dictionary:
    def __init__(
        self,
        names: dict[str, str],
        aliases: dict[str, str] | None = None,
        names_en: dict[str, str] | None = None,
        names_zh: dict[str, str] | None = None,
    ):
        self.names: dict[str, str] = dict(names)
        self.names_en: dict[str, str] = dict(names_en or {})
        self.names_zh: dict[str, str] = dict(names_zh or {})
        self.by_norm: dict[str, str] = {}
        for item_id, name in self.names.items():
            key = normalize(name)
            if key and key not in self.by_norm:
                self.by_norm[key] = item_id
        for item_id, name in self.names_en.items():
            key = normalize(name)
            if key and key not in self.by_norm:
                self.by_norm[key] = item_id
        for item_id, name in self.names_zh.items():
            key = normalize(name)
            if key and key not in self.by_norm:
                self.by_norm[key] = item_id
        if aliases:
            for alias, item_id in aliases.items():
                if not isinstance(alias, str) or not isinstance(item_id, str):
                    continue
                key = normalize(alias)
                if key and key not in self.by_norm:
                    self.by_norm[key] = item_id

    @classmethod
    def from_files(
        cls,
        ru_names_path: Path,
        aliases_path: Path | None = None,
        zh_names_path: Path | None = None,
        trade2_bases_path: Path | None = None,
    ) -> "Dictionary":
        names: dict[str, str] = {}
        names_en: dict[str, str] = {}
        names_zh: dict[str, str] = {}
        try:
            raw = json.loads(Path(ru_names_path).read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            raw = {}
        items = raw.get("items") if isinstance(raw, dict) else None
        if isinstance(items, dict):
            for item_id, info in items.items():
                if isinstance(info, dict) and info.get("name_ru"):
                    names[item_id] = info["name_ru"]
                    if info.get("name_en"):
                        names_en[item_id] = info["name_en"]

        if zh_names_path is not None:
            try:
                raw_zh = json.loads(Path(zh_names_path).read_text(encoding="utf-8"))
            except (OSError, ValueError, TypeError):
                raw_zh = {}
            zh_items = raw_zh.get("items") if isinstance(raw_zh, dict) else None
            if isinstance(zh_items, dict):
                for item_id, info in zh_items.items():
                    if isinstance(info, dict) and info.get("name_zh"):
                        names_zh[item_id] = info["name_zh"]
                        if info.get("name_en") and item_id not in names_en:
                            names_en[item_id] = info["name_en"]

        aliases: dict[str, str] = {}
        if aliases_path is not None:
            try:
                raw_aliases = json.loads(Path(aliases_path).read_text(encoding="utf-8"))
            except (OSError, ValueError, TypeError):
                raw_aliases = {}
            if isinstance(raw_aliases, dict):
                for alias, item_id in raw_aliases.items():
                    if isinstance(alias, str) and isinstance(item_id, str) and alias.strip():
                        aliases[alias] = item_id

        if trade2_bases_path is not None:
            try:
                raw_trade2 = json.loads(Path(trade2_bases_path).read_text(encoding="utf-8"))
            except (OSError, ValueError, TypeError):
                raw_trade2 = {}
            ru_bases = raw_trade2.get("ru") if isinstance(raw_trade2, dict) else None
            display_ru = raw_trade2.get("display_ru") if isinstance(raw_trade2, dict) else None
            if isinstance(ru_bases, dict):
                display = display_ru if isinstance(display_ru, dict) else {}
                for key_ru, en_name in ru_bases.items():
                    if not isinstance(key_ru, str) or not isinstance(en_name, str):
                        continue
                    item_id = "base-" + re.sub(r"[^a-z0-9]+", "-", en_name.lower()).strip("-")
                    ru_name = display.get(key_ru) if isinstance(display.get(key_ru), str) else key_ru
                    if item_id and ru_name:
                        names.setdefault(item_id, ru_name)
                        names_en.setdefault(item_id, en_name)

        return cls(names, aliases, names_en, names_zh)

    @classmethod
    def from_cache_dir(cls, cache_dir: str | Path) -> "Dictionary":
        cache = Path(cache_dir)
        return cls.from_files(
            cache / "ru_names.json",
            cache / "aliases.json",
            cache / "zh_names.json",
            cache / "trade2_bases.json",
        )

    def lookup(self, text: str, threshold: float = 0.82) -> list[tuple[str, float]]:
        norm = normalize(text)
        if not norm or not self.by_norm:
            return []
        if norm in self.by_norm:
            return [(self.by_norm[norm], 1.0)]

        matches: list[tuple[str, float]] = []
        matcher = difflib.SequenceMatcher(None, norm, "")
        norm_len = len(norm)
        for key, item_id in self.by_norm.items():
            key_len = len(key)
            max_len = norm_len + key_len
            if max_len and (20000 * min(norm_len, key_len)) // max_len < int(threshold * 10000):
                continue
            matcher.set_seq2(key)
            if matcher.quick_ratio() < threshold:
                continue
            ratio = matcher.ratio()
            if ratio >= threshold:
                matches.append((item_id, ratio))
        matches.sort(key=lambda pair: pair[1], reverse=True)
        return matches[:5]

    def name_ru(self, item_id: str) -> str | None:
        return self.names.get(item_id)

    def name_en(self, item_id: str) -> str | None:
        return self.names_en.get(item_id)

    def name_zh(self, item_id: str) -> str | None:
        return self.names_zh.get(item_id)
