import argparse
import json
import os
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
    stats, report = reconcile_stat_entries(stats, fetch_trade2_stats(session))
    print(
        f"  сверка с trade2: оставлено {report['kept']}, "
        f"заменено {len(report['remapped'])}, убрано {len(report['dropped'])}",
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
