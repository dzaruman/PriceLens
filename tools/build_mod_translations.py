"""Сборка словаря шаблонов модов en -> ru с poe2db.tw.

Скачивает парные страницы /us/ и /ru/ (классы предметов, уникальные предметы,
осквернённые моды), выравнивает строки модов и сохраняет шаблоны
(числа заменены на #) в cache/mod_translations.json.
"""

import argparse
import html
import json
import re
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pricelens.mod_stats import normalize_mod_text  # noqa: E402

BASE_URL = "https://poe2db.tw"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) PriceLens"
TIMEOUT = 40
PAGES = (
    "Unique_item",
    "Desecrated_Modifiers",
)
MOD_BLOCK_RE = re.compile(
    r'<div class="(implicitMod|explicitMod|enchantMod|runeMod|fracturedMod|desecratedMod|craftedMod|sanctumMod|augmentMod)[^"]*"[^>]*>(.*?)</div>',
    re.S,
)
RANGE_RE = re.compile(r"\(\s*[-+]?\d+(?:[.,]\d+)?\s*[—–\-]\s*[-+]?\d+(?:[.,]\d+)?\s*\)")
NUMBER_RE = re.compile(r"[-+]?\d+(?:[.,]\d+)?")
TAG_RE = re.compile(r"<[^>]+>")
LINK_RE = re.compile(r'href="/ru/([A-Za-z0-9_\-]+)#ModifiersCalc"')
UNIQUE_ANCHOR_RE = re.compile(r'<a class="UniqueItem"[^>]*href="/[a-z]{2}/([^"]+)"')


def _clean_fragment(fragment: str) -> str:
    value = re.sub(r'<span class="ndash">—</span>', "—", fragment)
    value = TAG_RE.sub("", value)
    value = html.unescape(value)
    value = re.sub(r"\s+", " ", value).strip()
    return value


def text_template(text: str) -> str:
    value = RANGE_RE.sub("#", str(text or ""))
    value = NUMBER_RE.sub("#", value)
    value = re.sub(r"\s+", " ", value).strip()
    return value


def template_key(text: str) -> str:
    return normalize_mod_text(text_template(text))


def extract_mods(html_text: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for match in MOD_BLOCK_RE.finditer(html_text):
        kind = match.group(1)
        text = _clean_fragment(match.group(2))
        if text and "{{{" not in text and "Import Item" not in text and "Close" not in text:
            out.append((kind, text))
    return out


def split_unique_blocks(html_text: str) -> dict[str, list[tuple[str, str]]]:
    blocks: dict[str, list[tuple[str, str]]] = {}
    anchors = list(UNIQUE_ANCHOR_RE.finditer(html_text))
    for index, match in enumerate(anchors):
        slug = match.group(1)
        start = match.start()
        end = anchors[index + 1].start() if index + 1 < len(anchors) else len(html_text)
        chunk = html_text[start:end]
        mods = extract_mods(chunk)
        if mods:
            blocks.setdefault(slug, mods)
    return blocks


def fetch(session: requests.Session, lang: str, page: str) -> str:
    url = f"{BASE_URL}/{lang}/{page}"
    try:
        response = session.get(url, timeout=TIMEOUT)
    except requests.RequestException:
        return ""
    if response.status_code != 200 or not response.text:
        return ""
    return response.text


def add_pair(pairs: dict[str, str], en_text: str, ru_text: str) -> None:
    en_text = str(en_text or "").strip()
    ru_text = str(ru_text or "").strip()
    if not en_text or not ru_text or en_text == ru_text:
        return
    key = template_key(en_text)
    if not key or key in pairs:
        return
    ru_template = text_template(ru_text)
    if ru_template.count("#") != key.count("#"):
        return
    pairs[key] = ru_template


def build_translations(pages=PAGES, max_workers: int = 8) -> dict:
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})
    page_names: list[str] = []
    for page in pages:
        if page not in page_names:
            page_names.append(page)
    # Классы предметов со страницы /ru/Modifiers
    modifiers_html = fetch(session, "ru", "Modifiers")
    for name in LINK_RE.findall(modifiers_html):
        if name not in page_names:
            page_names.append(name)

    pairs: dict[str, str] = {}
    stats = {"pages": 0, "mismatched_pages": 0, "unique_mods": 0}

    def load_page(page: str):
        return page, fetch(session, "us", page), fetch(session, "ru", page)

    with ThreadPoolExecutor(max_workers=max(2, int(max_workers or 8))) as pool:
        results = list(pool.map(load_page, page_names))

    for page, us_html, ru_html in results:
        if not us_html or not ru_html:
            continue
        if page == "Unique_item":
            us_blocks = split_unique_blocks(us_html)
            ru_blocks = split_unique_blocks(ru_html)
            for slug, us_mods in us_blocks.items():
                ru_mods = ru_blocks.get(slug)
                if not ru_mods or len(us_mods) != len(ru_mods):
                    continue
                for (_, en_text), (_, ru_text) in zip(us_mods, ru_mods):
                    before = len(pairs)
                    add_pair(pairs, en_text, ru_text)
                    if len(pairs) > before:
                        stats["unique_mods"] += 1
            stats["pages"] += 1
            continue
        us_mods = extract_mods(us_html)
        ru_mods = extract_mods(ru_html)
        if not us_mods or len(us_mods) != len(ru_mods):
            stats["mismatched_pages"] += 1
            continue
        for (_, en_text), (_, ru_text) in zip(us_mods, ru_mods):
            add_pair(pairs, en_text, ru_text)
        stats["pages"] += 1

    return {
        "source": "poe2db.tw (ru/us mod strings)",
        "stats": stats,
        "templates": pairs,
    }


def _write_json_atomic(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with open(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, separators=(",", ":"))
        Path(tmp_name).replace(path)
    except Exception:
        try:
            Path(tmp_name).unlink()
        except OSError:
            pass
        raise


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Сборка словаря переводов модов с poe2db.tw")
    parser.add_argument("--output", default="", help="путь к итоговому JSON")
    args = parser.parse_args(argv)
    result = build_translations()
    root = Path(__file__).resolve().parent.parent
    output = Path(args.output) if args.output else root / "cache" / "mod_translations.json"
    _write_json_atomic(output, result)
    print(
        f"Словарь переводов модов: {len(result['templates'])} шаблонов "
        f"(страниц: {result['stats']['pages']}, пропущено: {result['stats']['mismatched_pages']})"
    )
    print(f"Сохранено: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
