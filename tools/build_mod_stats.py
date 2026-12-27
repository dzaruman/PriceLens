import argparse
import json
import os
import re
import sys
import tempfile
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pricelens.mod_stats import normalize_mod_text
from pricelens.ninja_client import USER_AGENT

EE2_DATA_URL = "https://raw.githubusercontent.com/kvan7/Exiled-Exchange-2/master/dataParser/output"
TRADE2_STATS_URL = "https://www.pathofexile.com/api/trade2/data/stats"
LANGUAGES = ("ru", "en")
TIMEOUT_SECONDS = 40


def _read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_json_atomic(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _fetch_lines(session, url: str) -> list[dict]:
    response = session.get(url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT_SECONDS)
    response.raise_for_status()
    entries: list[dict] = []
    for line in response.text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            value = json.loads(line)
        except ValueError:
            continue
        if isinstance(value, dict):
            entries.append(value)
    return entries


def fetch_trade2_stats(session) -> dict:
    """Живой справочник статов trade2: id -> английский шаблон текста."""
    try:
        response = session.get(
            TRADE2_STATS_URL, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT_SECONDS
        )
        response.raise_for_status()
        data = response.json()
    except Exception:
        return {}
    out: dict[str, str] = {}
    for group in (data.get("result") if isinstance(data, dict) else None) or []:
        if not isinstance(group, dict):
            continue
        for entry in group.get("entries") or []:
            if not isinstance(entry, dict):
                continue
            stat_id = str(entry.get("id") or "")
            text = str(entry.get("text") or "")
            if stat_id and text:
                out[stat_id] = text
    return out


def reconcile_stat_entries(stats: list[dict], live_texts: dict) -> tuple[list[dict], dict]:
    """Сверить id статов с живым trade2: заменить переименованные и убрать отсутствующие.

    Для отсутствующего id ищется единственный живой стат того же типа с тем же
    нормализованным английским шаблоном. Если совпадения нет, id убирается,
    чтобы в запрос trade2 не уходил несуществующий фильтр. Записи с одним
    текстом без id сохраняются для переводов превью.
    """
    from pricelens.mod_stats import normalize_mod_text

    report = {"kept": 0, "remapped": [], "dropped": []}
    if not live_texts:
        for entry in stats:
            for stat_id in (entry.get("ids") or {}).values():
                report["kept"] += 1 if stat_id in live_texts else 0
        return stats, report
    by_kind_text: dict[tuple[str, str], list[str]] = {}
    for stat_id, text in live_texts.items():
        kind = stat_id.split(".", 1)[0]
        key = normalize_mod_text(text)
        if key:
            by_kind_text.setdefault((kind, key), []).append(stat_id)
    result: list[dict] = []
    for entry in stats:
        ids = entry.get("ids") if isinstance(entry.get("ids"), dict) else {}
        en_keys: list[str] = []
        for matcher in ((entry.get("matchers") or {}).get("en") or []):
            key = normalize_mod_text(matcher)
            if key and key not in en_keys:
                en_keys.append(key)
        new_ids: dict[str, str] = {}
        for kind, stat_id in ids.items():
            if stat_id in live_texts:
                new_ids[kind] = stat_id
                report["kept"] += 1
                continue
            prefix = str(stat_id).split(".", 1)[0]
            candidates: list[str] = []
            for key in en_keys:
                for candidate in by_kind_text.get((prefix, key), []):
                    if candidate not in candidates:
                        candidates.append(candidate)
            if len(candidates) == 1:
                new_ids[kind] = candidates[0]
                report["remapped"].append((stat_id, candidates[0]))
            else:
                report["dropped"].append(stat_id)
        updated = dict(entry)
        updated["ids"] = new_ids
        result.append(updated)
    return result, report


# Русские шаблоны с poe2db (и локализованного trade2) для статов, которых
# ещё нет в старом словаре: моды плиток Бездны, Разлома, Делириума, Экспедиции,
# Храма и Заражения. Ключ — нормализованный английский шаблон из trade2.
LIVE_STAT_RU_MATCHERS: dict[str, list[str]] = {
    "breaches in map have #% increased pack size": [
        "#% увеличение размера групп монстров в разломах на карте",
    ],
    "unstable breaches in map spawn an additional rare monster when stabilised": [
        "нестабильные разломы на карте порождают дополнительного редкого монстра при стабилизации",
        "нестабильные разломы на карте порождают # дополнительных редких монстров при стабилизации",
        "нестабильные разломы на карте порождают # дополнительного редкого монстра при стабилизации",
    ],
    "unstable breaches in map take an additional second to collapse after timer is filled": [
        "нестабильные разломы на карте получают дополнительную секунду до разрушения при заполнении таймера",
        "нестабильные разломы на карте получают # дополнительных секунд(-ы) до разрушения при заполнении таймера",
        "нестабильные разломы на карте получают # дополнительных секунд до разрушения при заполнении таймера",
        "нестабильные разломы на карте получают # дополнительных секунды до разрушения при заполнении таймера",
    ],
    "unstable breaches in map have #% increased chance to contain vruun, marshal of xesht": [
        "в нестабильных разломах на карте с увеличенным на #% шансом может появиться руун, маршал ксешта",
        "в нестабильных разломах на карте с увеличенным на #% шансом может появиться вруун, маршал ксешта",
    ],
    "breach hives in map have an additional wave of hiveborn monsters": [
        "ульи разлома на карте выпускают дополнительную волну ульерожденных",
        "ульи разлома на карте выпускают дополнительных волн ульерожденных",
        "ульи разлома на карте выпускают дополнительных волн ульерожденных: #",
    ],
    "#% increased effectiveness of rare breach monsters in map": [
        "#% увеличение эффективности редких монстров разлома на карте",
    ],
    "#% increased quantity of hiveblood found in map": [
        "#% увеличение количества находимой на карте крови улья",
    ],
    "#% increased quantity of wombgifts found in map": [
        "#% увеличение количества находимых на карте даров утробы",
    ],
    "wombgifts have #% chance to drop one level higher in map": [
        "дары утробы на карте с #% шансом могут выпасть на один уровень выше",
    ],
    "map has #% increased monster rarity": [
        "#% увеличение редкости монстров на карте",
    ],
    "abyssal monsters have #% increased effectiveness for each closed pit, up to #%": [
        "#% увеличение эффективности монстров бездны за каждый закрытый провал, вплоть до #%",
    ],
    "delirium fog in map applies #% increased deliriousness to players": [
        "туман делириума на карте накладывает #% увеличение бредовости на игроков",
    ],
    "delirium fog in map spawns #% increased mirror shards": [
        "туман делириума на карте порождает увеличенное на #% количество осколков зеркала",
    ],
    "#% increased expedition explosive area of effect in map": [
        "#% увеличение области действия взрывчатки экспедиции на карте",
    ],
    "monsters from verisium remnants drop #% increased verisium": [
        "#% увеличение количества веризия, выпадающего из монстров веризиевых реликтов",
    ],
    "the first unearthed runic monster will be a rare monster in map": [
        "первый раскопанный рунический монстр на карте будет редким",
    ],
    "expeditions contain # additional verisium sentry in map": [
        "экспедиции на карте содержат # дополнительного веризиевого стража",
    ],
    "expeditions contain # additional boss encased in ice in map": [
        "экспедиции на карте содержат # дополнительного заточенного босса",
    ],
    "expeditions contain # buried strongbox in map": [
        "экспедиции на карте содержат закопанных ларцов: #",
    ],
    "expeditions contain # vaal relic in map": [
        "экспедиции на карте содержат реликвий ваал: #",
    ],
    "expeditions have #% surpassing chance to contain an additional verisium remnant": [
        "экспедиции на карте с #% превосходящим шансом могут ссодержать дополнительный веризиевый реликт",
        "экспедиции на карте с #% превосходящим шансом могут содержать дополнительный веризиевый реликт",
    ],
    "expeditions have #% surpassing chance to duplicate runic monsters in map": [
        "экспедиции на карте с #% превосходящим шансом могут продублировать рунических монстров",
    ],
    "verisium remnants have #% chance to add an additional runic modifier in map": [
        "веризиевые реликты с #% шансом могут добавить на карту дополнительное руническое свойство",
    ],
    "#% increased expedition monster rarity in map": [
        "#% повышение редкости монстров экспедиции на карте",
    ],
    "#% increased pack size for monsters around vaal beacons in map": [
        "#% увеличение размера групп монстров вокруг маяков ваал на карте",
    ],
    "# extra pack of monsters around vaal beacons in map": [
        "# дополнительная группа монстров вокруг маяков ваал на карте",
    ],
    "#% chance for an extra packs of monsters around vaal beacons in map": [
        "#% шанс появления дополнительных групп монстров вокруг маяков ваал на карте",
    ],
    "#% increased chance vaal beacons summon additional monsters in map": [
        "маяки ваал на карте с увеличенным на #% шансом могут призвать дополнительных монстров",
    ],
    "#% chance to gain an additional crystal from vaal beacons in map": [
        "#% шанс получения дополнительного кристалла от маяков ваал на карте",
    ],
    "#% chance to add a vaal beacon unique monster to the map": [
        "#% шанс добавить уникального монстра маяков ваал на карту",
    ],
    "#% increased chance vaal beacon chests are rare in map": [
        "сундуки маяков ваал на карте с увеличенным на #% шансом будут редкими",
    ],
    "adds vaal beacons to a map # use remaining": [
        "добавляет маяки ваал на карту осталось зарядов - #",
    ],
    "map also counts as a water map": [
        "карта также считается водной картой",
    ],
    "map contains xilozoma, the maw-beast and many packs of beasts infused with the elements": [
        "map contains xilozoma, the maw-beast and many packs of beasts infused with the elements",
    ],
    "cannot be applied to hunting grounds": [
        "cannot be applied to hunting grounds",
    ],
}

# Дополнительные английские варианты текста для той же записи словаря.
LIVE_STAT_EXTRA_EN: dict[str, list[str]] = {
    "expeditions contain # buried strongbox in map": [
        "expeditions contain # buried strongboxes in map",
    ],
    "expeditions contain # vaal relic in map": [
        "expeditions contain # vaal relics in map",
    ],
    "unstable breaches in map spawn an additional rare monster when stabilised": [
        "unstable breaches in map spawn # additional rare monsters when stabilised",
    ],
    "breach hives in map have an additional wave of hiveborn monsters": [
        "breach hives in map have # additional waves of hiveborn monsters",
    ],
    "adds vaal beacons to a map # use remaining": [
        "adds vaal beacons to a map # uses remaining",
    ],
}

# Отдельные записи для вариантов, у которых русский текст отличается от
# основного (уменьшение/увеличение, единственное/множественное число).
EXTRA_STAT_VARIANTS: list[dict] = [
    {
        "id": "explicit.stat_1210760818",
        "en": ["breaches in map have #% reduced pack size"],
        "ru": ["#% уменьшение размера групп монстров в разломах на карте"],
    },
    {
        "id": "explicit.stat_1769611692",
        "en": ["delirium fog in area applies #% increased deliriousness to players"],
        "ru": ["туман делириума в области накладывает #% увеличение бредовости на игроков"],
    },
    {
        "id": "explicit.stat_1769611692",
        "en": ["delirium fog in map applies #% reduced deliriousness to players"],
        "ru": ["туман делириума на карте накладывает #% уменьшение бредовости на игроков"],
    },
    {
        "id": "explicit.stat_1769611692",
        "en": ["delirium fog in area applies #% reduced deliriousness to players"],
        "ru": ["туман делириума в области накладывает #% уменьшение бредовости на игроков"],
    },
    {
        "id": "explicit.stat_1109460697",
        "en": ["expeditions contain # additional verisium sentries in map"],
        "ru": ["экспедиции на карте содержат # дополнительных веризиевых стражей"],
    },
    {
        "id": "explicit.stat_1183698646",
        "en": ["expeditions contain # additional bosses encased in ice in map"],
        "ru": ["экспедиции на карте содержат # дополнительных заточенных боссов"],
    },
    {
        "id": "explicit.stat_3963944561",
        "en": ["the first # unearthed runic monsters will be rare monsters in map"],
        "ru": ["первый # раскопанных рунический монстра(-ов) на карте будут редкими"],
    },
    {
        "id": "explicit.stat_3294218801",
        "en": ["# extra packs of monsters around vaal beacons in map"],
        "ru": ["# дополнительные группы монстров вокруг маяков ваал на карте"],
    },
]


def merge_live_trade2_stats(
    stats: list[dict],
    live_texts: dict[str, str],
    ru_matchers: dict[str, list[str]] | None = None,
) -> tuple[list[dict], dict]:
    """Дописать в словарь живые статы trade2, которых нет в словаре.

    Берутся только статы, для которых известен русский шаблон из ru_matchers:
    так добавляются новые моды (например, плиток Разлома), а не весь объём
    живого trade2. Шаблон дописывается к существующей записи с тем же stat id
    (у одного id в trade2 бывает несколько текстов, например
    explicit.stat_1210760818), иначе создаётся новая запись.
    """
    ru_map = LIVE_STAT_RU_MATCHERS if ru_matchers is None else ru_matchers
    report: dict = {"added": [], "texts": []}
    if not live_texts:
        return stats, report

    by_text: dict[str, dict] = {}
    for entry in stats:
        for text in ((entry.get("matchers") or {}).get("en") or []):
            key = normalize_mod_text(text)
            if key:
                by_text.setdefault(key, entry)

    for stat_id, raw_text in live_texts.items():
        kind = str(stat_id).split(".", 1)[0]
        key = normalize_mod_text(raw_text)
        if not key or key not in ru_map:
            continue
        # Отдельная запись на каждый новый текст: у одного stat id в trade2
        # бывают разные моды (например, убийство/плотность и размер групп у
        # explicit.stat_1210760818), и переводить их нужно разными шаблонами.
        entry = by_text.get(key)
        if entry is None:
            entry = {"id": str(stat_id), "better": 1, "matchers": {}, "ids": {}}
            stats.append(entry)
            by_text[key] = entry
            report["added"].append(str(stat_id))
        ids = entry.setdefault("ids", {})
        if kind and kind not in ids:
            ids[kind] = str(stat_id)
        matchers = entry.setdefault("matchers", {})
        en_bucket = matchers.setdefault("en", [])
        for en_text in [key] + list(LIVE_STAT_EXTRA_EN.get(key) or []):
            en_key = normalize_mod_text(en_text)
            if en_key and en_key not in en_bucket:
                en_bucket.append(en_key)
                report["texts"].append((str(stat_id), en_key))
        for ru in ru_map.get(key) or []:
            ru_key = normalize_mod_text(ru)
            if not ru_key:
                continue
            ru_bucket = matchers.setdefault("ru", [])
            if ru_key not in ru_bucket:
                ru_bucket.append(ru_key)
                report["texts"].append((str(stat_id), ru_key))
    return stats, report


_AFFINITY_STAT_RE = re.compile(r"^Grants (Lesser|Moderate|Greater) (.+) Affinity$")

# Тексты уникального алмаза «Наказ Бледного владыки» (Pale Sovereign's Demand):
# не фильтры trade2, а шаблоны для перевода и подсказок.
UNIQUE_AFFINITY_TEMPLATES: tuple[tuple[str, str], ...] = (
    ("Grants a random Lesser Affinity", "Дарует случайное Lesser Affinity"),
    ("Grants a random Moderate Affinity", "Дарует случайное Moderate Affinity"),
    ("Grants (0-1) random Greater Affinity", "Дарует (0-1) случайное Greater Affinity"),
)


def merge_affinity_stats(stats: list[dict], live_texts: dict[str, str]) -> tuple[list[dict], dict]:
    """Добавить в словарь свойства-аффинитеты (например, алмаза «Наказ Бледного владыки»).

    В trade2 каждый аффинитет — отдельный option-стат с id вида explicit.stat_1867001943|7
    («Grants Lesser Vitae Affinity»); русский клиент показывает ту же строку как
    «Дарует Lesser Vitae Affinity». Плюс три текстовых шаблона самого уникального алмаза.
    """
    report: dict = {"added": []}
    if not live_texts:
        return stats, report
    by_en: dict[str, dict] = {}
    for entry in stats:
        for text in ((entry.get("matchers") or {}).get("en") or []):
            key = normalize_mod_text(text)
            if key:
                by_en.setdefault(key, entry)
    for stat_id, raw_text in live_texts.items():
        text = str(raw_text or "")
        match = _AFFINITY_STAT_RE.match(text)
        if not match or "|" not in str(stat_id):
            continue
        tier, name = match.group(1), match.group(2)
        en_key = normalize_mod_text(text)
        ru_key = normalize_mod_text("Дарует " + text[len("Grants "):])
        entry = by_en.get(en_key)
        if entry is None:
            slug = "grants_" + tier.lower() + "_" + re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") + "_affinity"
            entry = {
                "id": slug,
                "better": 1,
                "matchers": {"ru": [ru_key], "en": [en_key]},
                "ids": {"explicit": str(stat_id)},
            }
            stats.append(entry)
            by_en[en_key] = entry
            report["added"].append(str(stat_id))
            continue
        kind = str(stat_id).split(".", 1)[0]
        if kind:
            entry.setdefault("ids", {}).setdefault(kind, str(stat_id))
        matchers = entry.setdefault("matchers", {})
        for lang, key in (("ru", ru_key), ("en", en_key)):
            bucket = matchers.setdefault(lang, [])
            if key not in bucket:
                bucket.append(key)
    for en_text, ru_text in UNIQUE_AFFINITY_TEMPLATES:
        en_key = normalize_mod_text(en_text)
        ru_key = normalize_mod_text(ru_text)
        if not en_key or en_key in by_en:
            continue
        entry = {
            "id": "pale_sovereigns_demand_" + re.sub(r"[^a-z0-9]+", "_", en_text.lower()).strip("_"),
            "better": 1,
            "matchers": {"ru": [ru_key], "en": [en_key]},
            "ids": {},
        }
        stats.append(entry)
        by_en[en_key] = entry
        report["added"].append(entry["id"])
    return stats, report


def append_extra_stat_variants(
    stats: list[dict],
    live_texts: dict[str, str],
    variants: list[dict] | None = None,
) -> tuple[list[dict], dict]:
    """Добавить отдельные записи для вариантов модов (уменьшение/множественное число)."""
    items = EXTRA_STAT_VARIANTS if variants is None else variants
    report: dict = {"added": [], "texts": []}
    by_text: dict[str, dict] = {}
    for entry in stats:
        for text in ((entry.get("matchers") or {}).get("en") or []):
            key = normalize_mod_text(text)
            if key:
                by_text.setdefault(key, entry)
    for spec in items:
        stat_id = str(spec.get("id") or "")
        en_list = [normalize_mod_text(t) for t in spec.get("en") or [] if normalize_mod_text(t)]
        ru_list = [normalize_mod_text(t) for t in spec.get("ru") or [] if normalize_mod_text(t)]
        if not stat_id or not en_list:
            continue
        entry = by_text.get(en_list[0])
        if entry is None:
            entry = {"id": stat_id, "better": 1, "matchers": {}, "ids": {}}
            stats.append(entry)
            report["added"].append(stat_id)
        kind = stat_id.split(".", 1)[0]
        if (not live_texts or stat_id in live_texts) and kind:
            entry.setdefault("ids", {}).setdefault(kind, stat_id)
        matchers = entry.setdefault("matchers", {})
        en_bucket = matchers.setdefault("en", [])
        for key in en_list:
            by_text.setdefault(key, entry)
            if key not in en_bucket:
                en_bucket.append(key)
                report["texts"].append((stat_id, key))
        ru_bucket = matchers.setdefault("ru", [])
        for key in ru_list:
            if key not in ru_bucket:
                ru_bucket.append(key)
                report["texts"].append((stat_id, key))
    return stats, report


def build_mod_stats(session, languages=LANGUAGES, base_url: str = EE2_DATA_URL) -> dict:
    entries: dict[str, dict] = {}
    order: list[str] = []
    for language in languages:
        for entry in _fetch_lines(session, f"{base_url}/{language}/stats.ndjson"):
            ids_raw = ((entry.get("trade") or {}).get("ids")) or {}
            ids: dict[str, str] = {}
            if isinstance(ids_raw, dict):
                for kind, values in ids_raw.items():
                    if isinstance(values, list) and values:
                        ids[str(kind)] = str(values[0])
                    elif isinstance(values, str) and values:
                        ids[str(kind)] = values
            if not ids:
                continue
            matchers: list[str] = []
            for matcher in entry.get("matchers") or []:
                text = matcher.get("string") if isinstance(matcher, dict) else matcher
                if not isinstance(text, str):
                    continue
                norm = normalize_mod_text(text)
                if norm and norm not in matchers:
                    matchers.append(norm)
            if not matchers:
                continue
            key = str(entry.get("id") or entry.get("ref") or "").strip()
            if not key:
                continue
            target = entries.get(key)
            if target is None:
                target = {
                    "id": key,
                    "better": entry.get("better", 1),
                    "matchers": {},
                    "ids": ids,
                }
                entries[key] = target
                order.append(key)
            else:
                for kind, stat_id in ids.items():
                    target["ids"].setdefault(kind, stat_id)
            bucket = target["matchers"].setdefault(language, [])
            for norm in matchers:
                if norm not in bucket:
                    bucket.append(norm)
    stats = [entries[key] for key in order]
    live_texts = fetch_trade2_stats(session)
    stats, report = reconcile_stat_entries(stats, live_texts)
    stats, added = merge_live_trade2_stats(stats, live_texts)
    stats, extra = append_extra_stat_variants(stats, live_texts)
    stats, affinity = merge_affinity_stats(stats, live_texts)
    print(
        f"  сверка с trade2: оставлено {report['kept']}, "
        f"заменено {len(report['remapped'])}, убрано {len(report['dropped'])}; "
        f"добавлено новых статов {len(added['added'])}, шаблонов {len(added['texts'])}; "
        f"вариантов {len(extra['added'])}/{len(extra['texts'])}; "
        f"аффинитетов {len(affinity['added'])}",
        flush=True,
    )
    return {
        "source": "Exiled Exchange 2 data (MIT, https://github.com/kvan7/Exiled-Exchange-2), game strings (Grinding Gear Games)",
        "languages": list(languages),
        "stats": stats,
    }


def build_base_types(session, languages=LANGUAGES, base_url: str = EE2_DATA_URL) -> dict:
    bases: dict[str, dict[str, str]] = {}
    uniques: dict[str, dict[str, str]] = {}
    unique_bases: dict[str, str] = {}
    for language in languages:
        lang_bases: dict[str, str] = {}
        lang_uniques: dict[str, str] = {}
        for entry in _fetch_lines(session, f"{base_url}/{language}/items.ndjson"):
            name = str(entry.get("name") or "").strip()
            ref = str(entry.get("refName") or "").strip()
            if not name or not ref:
                continue
            namespace = str(entry.get("namespace") or "")
            if namespace == "ITEM":
                lang_bases[name] = ref
            elif namespace == "UNIQUE":
                lang_uniques[name] = ref
                unique = entry.get("unique") if isinstance(entry.get("unique"), dict) else {}
                base = str(unique.get("base") or "").strip()
                if base:
                    unique_bases[ref] = base
        bases[language] = lang_bases
        uniques[language] = lang_uniques
    return {
        "source": "Exiled Exchange 2 data (MIT, https://github.com/kvan7/Exiled-Exchange-2), game strings (Grinding Gear Games)",
        "bases": bases,
        "uniques": uniques,
        "unique_bases": unique_bases,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Сборка словарей модов и базовых типов для прайс-чека")
    parser.add_argument("--language", action="append", choices=sorted(LANGUAGES), dest="languages")
    args = parser.parse_args()
    languages = args.languages or list(LANGUAGES)
    root = Path(__file__).resolve().parent.parent
    cache = root / "cache"
    session = requests.Session()
    print(f"Словарь модов ({', '.join(languages)})…")
    mod_stats = build_mod_stats(session, languages=languages)
    _write_json_atomic(cache / "mod_stats.json", mod_stats)
    print(f"  статов: {len(mod_stats['stats'])}")
    print("Базовые типы и уникальные предметы…")
    base_types = build_base_types(session, languages=languages)
    _write_json_atomic(cache / "base_types.json", base_types)
    print(
        f"  баз: {sum(len(v) for v in base_types['bases'].values())}, "
        f"уников: {sum(len(v) for v in base_types['uniques'].values())}"
    )
    print("Готово.")


if __name__ == "__main__":
    main()
