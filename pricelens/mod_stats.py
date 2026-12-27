from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

_RANGE_RE = re.compile(
    r"\(\s*[-+]?\d+(?:[.,]\d+)?\s*[—–\-]\s*[-+]?\d+(?:[.,]\d+)?\s*\)"
)
_NUMBER_RE = re.compile(r"[-+]?\d+(?:[.,]\d+)?")
_SPACE_RE = re.compile(r"\s+")
_NAME_PUNCT_RE = re.compile(r"[^0-9a-zа-яё]+", re.IGNORECASE)
_TAG_WITH_PIPE_RE = re.compile(r"\[[^\[\]]*\|([^\[\]]+)\]")
_TAG_ONLY_RE = re.compile(r"\[([^\[\]]+)\]")


def strip_trade_tags(text: str) -> str:
    value = _TAG_WITH_PIPE_RE.sub(r"\1", str(text or ""))
    return _TAG_ONLY_RE.sub(r"\1", value)


def _template_text(text: str) -> str:
    value = _RANGE_RE.sub("#", str(text or ""))
    value = _NUMBER_RE.sub("#", value)
    return _SPACE_RE.sub(" ", value).strip()


def _template_key(text: str) -> str:
    return normalize_mod_text(_template_text(text))


_WORD_RE = re.compile(r"[a-z]+")


def _singularize_word(word: str) -> str:
    if len(word) <= 3:
        return word
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith(("ches", "shes", "xes", "zes", "sses")):
        return word[:-2]
    if word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def _lemma_key(text: str) -> str:
    key = _template_key(text)
    return _WORD_RE.sub(lambda match: _singularize_word(match.group(0)), key)

_KIND_ORDER = ("explicit", "implicit", "enchant", "rune", "fractured", "desecrated", "augment", "sanctum")


def normalize_mod_text(text: str) -> str:
    value = str(text or "").lower().replace("ё", "е")
    value = _RANGE_RE.sub("", value)
    value = _NUMBER_RE.sub("#", value)
    value = value.replace("—", "-").replace("–", "-").replace("+", "")
    value = _SPACE_RE.sub(" ", value).strip()
    return value.strip(" .:;")


def _normalize_name(text: str) -> str:
    value = str(text or "").lower().replace("ё", "е").replace("\xa0", " ")
    value = _NAME_PUNCT_RE.sub(" ", value)
    return _SPACE_RE.sub(" ", value).strip()


def _lang_code(language: str | None) -> str:
    code = str(language or "ru").strip().lower()
    return "en" if code.startswith("en") else "ru"


@dataclass
class StatMatch:
    stat_id: str
    kind: str
    better: int
    placeholders: int
    ref_id: str = ""
    all_ids: tuple[str, ...] = ()

    def all_stat_ids(self) -> tuple[str, ...]:
        if self.all_ids:
            return self.all_ids
        return (self.stat_id,) if self.stat_id else ()


class ModStats:
    def __init__(self, data: dict | None = None, translations: dict | None = None) -> None:
        self._by_lang: dict[str, dict[str, list[tuple[dict, dict]]]] = {}
        self._translations: dict[str, str] = {}
        self._text_ids: dict[str, dict[str, dict[str, str]]] = {}
        self._weapon_text_ids: dict[str, dict[str, dict[str, str]]] = {}
        for attr, field in (("_text_ids", "text_ids"), ("_weapon_text_ids", "weapon_text_ids")):
            raw_text_ids = data.get(field) if isinstance(data, dict) else None
            if not isinstance(raw_text_ids, dict):
                continue
            target = getattr(self, attr)
            for lang, mapping in raw_text_ids.items():
                if not isinstance(mapping, dict):
                    continue
                lang_map: dict[str, dict[str, str]] = {}
                for text_key, kinds in mapping.items():
                    if isinstance(text_key, str) and isinstance(kinds, dict):
                        lang_map[text_key] = {
                            str(kind): str(stat_id)
                            for kind, stat_id in kinds.items()
                            if isinstance(kind, str) and isinstance(stat_id, str) and stat_id
                        }
                target[str(lang)] = lang_map
        if isinstance(translations, dict):
            templates = translations.get("templates") if isinstance(translations.get("templates"), dict) else translations
            for key, value in templates.items():
                if isinstance(key, str) and isinstance(value, str) and key and value:
                    self._translations.setdefault(_lemma_key(key), value)
        entries = (data or {}).get("stats") if isinstance(data, dict) else None
        for entry in entries or []:
            if not isinstance(entry, dict):
                continue
            ids = entry.get("ids") if isinstance(entry.get("ids"), dict) else {}
            ids = {
                str(kind): str(stat_id)
                for kind, stat_id in ids.items()
                if isinstance(kind, str) and isinstance(stat_id, str) and stat_id
            }
            matchers = entry.get("matchers") if isinstance(entry.get("matchers"), dict) else {}
            for lang, texts in matchers.items():
                index = self._by_lang.setdefault(str(lang), {})
                for text in texts or []:
                    key = normalize_mod_text(text)
                    if not key:
                        continue
                    index.setdefault(key, []).append((entry, ids))

    @classmethod
    def from_file(cls, path: str | Path) -> "ModStats":
        file_path = Path(path)
        try:
            data = json.loads(file_path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            data = None
        translations = None
        try:
            translations = json.loads((file_path.parent / "mod_translations.json").read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            translations = None
        return cls(data if isinstance(data, dict) else None, translations)

    @staticmethod
    def _ordered_ids(ids: dict) -> tuple[str, ...]:
        ordered: list[str] = []
        for kind in _KIND_ORDER:
            stat_id = ids.get(kind)
            if stat_id and stat_id not in ordered:
                ordered.append(stat_id)
        for kind in sorted(ids):
            stat_id = ids.get(kind)
            if stat_id and stat_id not in ordered:
                ordered.append(stat_id)
        return tuple(ordered)

    def _language_order(self, language: str) -> list[str]:
        primary = _lang_code(language)
        order = [primary]
        for code in ("ru", "en"):
            if code != primary and code in self._by_lang:
                order.append(code)
        return order

    def lookup(self, text: str, language: str = "ru") -> list[StatMatch]:
        key = normalize_mod_text(text)
        if not key:
            return []
        for lang in self._language_order(language):
            index = self._by_lang.get(lang, {})
            candidates = index.get(key) or []
            out: list[StatMatch] = []
            for entry, ids in candidates:
                all_ids = self._ordered_ids(ids)
                for kind in _KIND_ORDER:
                    stat_id = ids.get(kind)
                    if stat_id:
                        try:
                            better = int(entry.get("better", 1))
                        except (TypeError, ValueError):
                            better = 1
                        out.append(
                            StatMatch(
                                stat_id=stat_id,
                                kind=kind,
                                better=better,
                                placeholders=key.count("#"),
                                ref_id=str(entry.get("id") or ""),
                                all_ids=all_ids,
                            )
                        )
            if out:
                return out
        return []

    def match(
        self,
        text: str,
        language: str = "ru",
        kind: str = "explicit",
        *,
        weapon: bool | None = None,
    ) -> StatMatch | None:
        exact = self.match_kind(text, language, kind, weapon=weapon)
        if exact is not None:
            return exact
        matches = self.lookup(text, language)
        if not matches:
            return None
        for match in matches:
            if match.kind == kind:
                return match
        return matches[0]

    def match_kind(
        self,
        text: str,
        language: str = "ru",
        kind: str = "explicit",
        *,
        weapon: bool | None = None,
    ) -> StatMatch | None:
        key = normalize_mod_text(text)
        if not key:
            return None
        for lang in self._language_order(language):
            override = None
            if weapon:
                override = self._weapon_text_ids.get(lang, {}).get(key, {}).get(kind)
            if not override:
                override = self._text_ids.get(lang, {}).get(key, {}).get(kind)
            if override:
                return StatMatch(
                    stat_id=override,
                    kind=kind,
                    better=1,
                    placeholders=key.count("#"),
                    ref_id=key,
                    all_ids=(override,),
                )
            for entry, ids in self._by_lang.get(lang, {}).get(key) or []:
                stat_id = ids.get(kind)
                if not stat_id:
                    continue
                try:
                    better = int(entry.get("better", 1))
                except (TypeError, ValueError):
                    better = 1
                return StatMatch(
                    stat_id=stat_id,
                    kind=kind,
                    better=better,
                    placeholders=key.count("#"),
                    ref_id=str(entry.get("id") or ""),
                    all_ids=self._ordered_ids(ids),
                )
        return None

    def translate(self, text: str, from_language: str = "en", to_language: str = "ru") -> str:
        raw = strip_trade_tags(str(text or "").strip())
        if not raw:
            return ""
        source_lang = _lang_code(from_language)
        target_lang = _lang_code(to_language)
        if source_lang == target_lang:
            return raw
        key = normalize_mod_text(raw)
        if not key:
            return ""
        cleaned = _RANGE_RE.sub("", raw)
        numbers = [match.group(0) for match in _NUMBER_RE.finditer(cleaned)]
        for entry, _ids in self._by_lang.get(source_lang, {}).get(key) or []:
            matchers = entry.get("matchers") if isinstance(entry.get("matchers"), dict) else {}
            templates = matchers.get(target_lang) or []
            for template in templates:
                result = self._apply_template(template, numbers, raw)
                if result:
                    return result
        if source_lang == "en" and target_lang == "ru" and self._translations:
            template = self._translations.get(_lemma_key(raw))
            if template:
                result = self._apply_template(template, numbers, raw)
                if result:
                    return result
        return ""

    @staticmethod
    def _apply_template(template, numbers, raw: str) -> str:
        if not isinstance(template, str) or template.count("#") != len(numbers):
            return ""
        result = template
        for number in numbers:
            result = result.replace("#", number, 1)
        if raw[:1].isupper():
            result = result[:1].upper() + result[1:]
        return result


class BaseTypes:
    def __init__(self, data: dict | None = None) -> None:
        data = data if isinstance(data, dict) else {}
        self._bases: dict[str, dict[str, str]] = {}
        self._uniques: dict[str, dict[str, str]] = {}
        self._unique_bases: dict[str, str] = {}
        # Названия так, как их показывает trade2 на своём языке:
        # язык -> нормализованное имя -> отображаемое имя для запроса и ссылки.
        self._base_display: dict[str, dict[str, str]] = {"ru": {}, "en": {}}
        self._unique_display: dict[str, dict[str, str]] = {"ru": {}, "en": {}}
        self._base_ru_by_en: dict[str, str] = {}
        self._unique_en_to_ru: dict[str, str] = {}
        self._unique_ru_to_en: dict[str, str] = {}
        for lang, mapping in (data.get("bases") or {}).items():
            if not isinstance(mapping, dict):
                continue
            lang_key = str(lang)
            target = self._bases.setdefault(lang_key, {})
            display = self._base_display.setdefault(lang_key, {})
            for key, value in mapping.items():
                if not (isinstance(key, str) and isinstance(value, str)):
                    continue
                norm_key = _normalize_name(key)
                target[norm_key] = value
                display.setdefault(norm_key, key.strip())
                if lang_key == "ru":
                    self._base_ru_by_en.setdefault(_normalize_name(value), key.strip())
                else:
                    display.setdefault(_normalize_name(value), value.strip())
        for lang, mapping in (data.get("uniques") or {}).items():
            if not isinstance(mapping, dict):
                continue
            lang_key = str(lang)
            target = self._uniques.setdefault(lang_key, {})
            display = self._unique_display.setdefault(lang_key, {})
            for key, value in mapping.items():
                if not (isinstance(key, str) and isinstance(value, str)):
                    continue
                norm_key = _normalize_name(key)
                target[norm_key] = value
                display.setdefault(norm_key, key.strip())
                if lang_key == "ru":
                    self._unique_en_to_ru.setdefault(_normalize_name(value), key.strip())
                    self._unique_ru_to_en.setdefault(norm_key, _normalize_name(value))
                else:
                    display.setdefault(_normalize_name(value), value.strip())
        for name, base in (data.get("unique_bases") or {}).items():
            if isinstance(name, str) and isinstance(base, str):
                self._unique_bases[_normalize_name(name)] = base

    @classmethod
    def from_file(cls, path: str | Path) -> "BaseTypes":
        file_path = Path(path)
        try:
            data = json.loads(file_path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            data = None
        instance = cls(data if isinstance(data, dict) else None)
        ru_names = file_path.parent / "ru_names.json"
        try:
            extra = json.loads(ru_names.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            extra = None
        items = extra.get("items") if isinstance(extra, dict) else None
        if isinstance(items, dict):
            ru_bases = instance._bases.setdefault("ru", {})
            ru_uniques = instance._uniques.setdefault("ru", {})
            ru_base_display = instance._base_display.setdefault("ru", {})
            ru_unique_display = instance._unique_display.setdefault("ru", {})
            en_base_display = instance._base_display.setdefault("en", {})
            en_unique_display = instance._unique_display.setdefault("en", {})
            for value in items.values():
                if not isinstance(value, dict):
                    continue
                name_ru = str(value.get("name_ru") or "").strip()
                name_en = str(value.get("name_en") or "").strip()
                if not name_ru or not name_en:
                    continue
                key = _normalize_name(name_ru)
                en_key = _normalize_name(name_en)
                ru_bases.setdefault(key, name_en)
                ru_uniques.setdefault(key, name_en)
                ru_base_display.setdefault(key, name_ru)
                ru_unique_display.setdefault(key, name_ru)
                en_base_display.setdefault(en_key, name_en)
                en_unique_display.setdefault(en_key, name_en)
                instance._base_ru_by_en.setdefault(en_key, name_ru)
                instance._unique_en_to_ru.setdefault(en_key, name_ru)
                instance._unique_ru_to_en.setdefault(key, en_key)
        trade2 = file_path.parent / "trade2_bases.json"
        try:
            trade2_data = json.loads(trade2.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            trade2_data = None
        ru_trade2 = trade2_data.get("ru") if isinstance(trade2_data, dict) else None
        display_ru = trade2_data.get("display_ru") if isinstance(trade2_data, dict) else None
        display_en = trade2_data.get("display_en") if isinstance(trade2_data, dict) else None
        if isinstance(ru_trade2, dict):
            ru_bases = instance._bases.setdefault("ru", {})
            en_bases = instance._bases.setdefault("en", {})
            ru_base_display = instance._base_display.setdefault("ru", {})
            en_base_display = instance._base_display.setdefault("en", {})
            for name_ru, name_en in ru_trade2.items():
                if not (isinstance(name_ru, str) and isinstance(name_en, str) and name_ru and name_en):
                    continue
                ru_key = _normalize_name(name_ru)
                en_key = _normalize_name(name_en)
                ru_bases.setdefault(ru_key, name_en)
                en_bases.setdefault(en_key, name_en)
                ru_text = (
                    str(display_ru.get(ru_key) or name_ru).strip()
                    if isinstance(display_ru, dict)
                    else str(name_ru).strip()
                )
                en_text = (
                    str(display_en.get(en_key) or name_en).strip()
                    if isinstance(display_en, dict)
                    else str(name_en).strip()
                )
                # Каноническое написание с trade2 важнее написания из старых словарей.
                ru_base_display[ru_key] = ru_text
                en_base_display[en_key] = en_text
                instance._base_ru_by_en[en_key] = ru_text
        ru_unique_trade2 = (
            trade2_data.get("uniques_ru") if isinstance(trade2_data, dict) else None
        )
        if isinstance(ru_unique_trade2, dict):
            ru_uniques = instance._uniques.setdefault("ru", {})
            for name_ru, name_en in ru_unique_trade2.items():
                if isinstance(name_ru, str) and isinstance(name_en, str) and name_ru and name_en:
                    ru_uniques.setdefault(_normalize_name(name_ru), name_en)
        uniques_trade2_en = (
            trade2_data.get("uniques_en") if isinstance(trade2_data, dict) else None
        )
        if isinstance(uniques_trade2_en, dict):
            ru_unique_display = instance._unique_display.setdefault("ru", {})
            en_unique_display = instance._unique_display.setdefault("en", {})
            for name_en_key, name_ru in uniques_trade2_en.items():
                if not (
                    isinstance(name_en_key, str)
                    and isinstance(name_ru, str)
                    and name_en_key
                    and name_ru
                ):
                    continue
                ru_text = str(name_ru).strip()
                ru_key = _normalize_name(ru_text)
                en_key = _normalize_name(name_en_key)
                ru_unique_display[ru_key] = ru_text
                instance._unique_en_to_ru[en_key] = ru_text
                instance._unique_ru_to_en[ru_key] = en_key
                en_text = ""
                if isinstance(ru_unique_trade2, dict):
                    candidate = ru_unique_trade2.get(_normalize_name(ru_text))
                    if isinstance(candidate, str) and candidate.strip():
                        en_text = candidate.strip()
                if en_text:
                    en_unique_display[_normalize_name(en_text)] = en_text
                en_unique_display.setdefault(en_key, str(name_en_key).strip())
        unique_bases_trade2 = (
            trade2_data.get("unique_bases") if isinstance(trade2_data, dict) else None
        )
        if isinstance(unique_bases_trade2, dict):
            for name_en, base_en in unique_bases_trade2.items():
                if isinstance(name_en, str) and isinstance(base_en, str) and name_en and base_en:
                    instance._unique_bases.setdefault(_normalize_name(name_en), base_en)
        return instance

    def _contained_base(self, text: str, lang: str) -> str | None:
        query = " " + _normalize_name(text) + " "
        mapping = self._bases.get(lang, {})
        best_key = ""
        best_value = None
        for key, value in mapping.items():
            if len(key) < 3:
                continue
            if f" {key} " in query and len(key) > len(best_key):
                best_key = key
                best_value = value
        return best_value

    def base(self, name: str | None, language: str = "ru") -> str | None:
        text = str(name or "").strip()
        if not text:
            return None
        lang = _lang_code(language)
        if lang == "en":
            exact = self._bases.get("en", {}).get(_normalize_name(text))
            if exact:
                return exact
            contained = self._contained_base(text, "en")
            if contained:
                return contained
            return text
        found = self._bases.get(lang, {}).get(_normalize_name(text))
        if found:
            return found
        return self._contained_base(text, lang)

    def unique(self, name: str | None, language: str = "ru") -> str | None:
        text = str(name or "").strip()
        if not text:
            return None
        lang = _lang_code(language)
        if lang == "en":
            return text
        return self._uniques.get(lang, {}).get(_normalize_name(text))

    def search_base(self, name: str | None, language: str = "ru") -> str | None:
        """Название базы для запроса trade2 на языке language (ru — русская база, en — английская)."""
        text = str(name or "").strip()
        if not text:
            return None
        lang = _lang_code(language)
        key = _normalize_name(text)
        display = self._base_display.get(lang, {}).get(key)
        if display:
            return display
        if lang == "en":
            return self._bases.get("en", {}).get(key) or text
        return self._base_ru_by_en.get(key)

    def search_unique(self, name: str | None, language: str = "ru") -> str | None:
        """Название уникального предмета для запроса trade2 на языке language."""
        text = str(name or "").strip()
        if not text:
            return None
        lang = _lang_code(language)
        key = _normalize_name(text)
        display = self._unique_display.get(lang, {}).get(key)
        if display:
            return display
        if lang == "en":
            return self._uniques.get("en", {}).get(key) or text
        unique_en = self._uniques.get("ru", {}).get(key)
        if unique_en:
            return self._unique_en_to_ru.get(_normalize_name(unique_en))
        return None

    def unique_base(self, unique_name: str | None, language: str = "en") -> str | None:
        if not unique_name:
            return None
        lang = _lang_code(language)
        key = _normalize_name(unique_name)
        if lang == "ru":
            unique_en_key = self._unique_ru_to_en.get(key)
            if not unique_en_key:
                unique_en = self._uniques.get("ru", {}).get(key)
                if unique_en:
                    unique_en_key = _normalize_name(unique_en)
            if not unique_en_key:
                return None
            base_en = self._unique_bases.get(unique_en_key)
            if not base_en:
                return None
            return self.search_base(base_en, "ru")
        base_en = self._unique_bases.get(key)
        if not base_en:
            return None
        return self.search_base(base_en, "en") or base_en

    def find_name(self, text: str | None, language: str = "ru") -> str | None:
        value = str(text or "").strip()
        if not value:
            return None
        lang = _lang_code(language)
        candidates = [value]
        if lang == "ru":
            for candidate in list(candidates):
                replaced = candidate.replace("ё", "е").replace("Ё", "Е")
                if replaced not in candidates:
                    candidates.append(replaced)
        for candidate in candidates:
            found = self._bases.get(lang, {}).get(_normalize_name(candidate))
            if found:
                return found
        for candidate in candidates:
            found = self._uniques.get(lang, {}).get(_normalize_name(candidate))
            if found:
                return found
        return None

    def all_known_en(self, language: str = "ru") -> list[str]:
        noop_languages = {"en", "ru"}
        out: list[str] = []
        for lang, mapping in self._uniques.items():
            if lang in noop_languages:
                continue
            for key, value in mapping.items():
                if value and value not in out:
                    out.append(value)
        for lang, mapping in self._bases.items():
            if lang in noop_languages:
                continue
            for key, value in mapping.items():
                if value and value not in out:
                    out.append(value)
        return out

    def best_match(self, text: str | None, language: str = "ru", candidates=None) -> str | None:
        value = str(text or "").strip()
        if not value:
            return None
        lang = _lang_code(language)
        if lang == "en":
            return value
        normalized_value = _normalize_name(value)
        found = (
            self._base_display.get(lang, {}).get(normalized_value)
            or self._unique_display.get(lang, {}).get(normalized_value)
        )
        if found:
            return found
        mapping: dict[str, str] = {}
        for source in (
            self._base_display.get(lang, {}),
            self._unique_display.get(lang, {}),
        ):
            for key, target in source.items():
                mapping.setdefault(key, target)
        if not mapping:
            return None
        best_target = None
        best_score = 0.0
        try:
            from difflib import SequenceMatcher

            for key, target in mapping.items():
                score = SequenceMatcher(None, normalized_value, key).ratio()
                if score > best_score:
                    best_score = score
                    best_target = target
        except Exception:
            return None
        if best_score >= 0.78:
            return best_target
        return None
