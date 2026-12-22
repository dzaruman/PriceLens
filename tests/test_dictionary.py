import json
import sys
from pathlib import Path

from pricelens.dictionary import Dictionary, extract_title, extract_title_zh, normalize


def test_normalize_lowercases_yo_and_strips_punctuation():
    assert normalize("Божественная  СФЕРА — Ёж!") == "божественная сфера еж"


def test_lookup_exact_match():
    d = Dictionary({"divine": "Божественная сфера"})
    assert d.lookup("  Божественная сфера ") == [("divine", 1.0)]


def test_lookup_fuzzy_typo_returns_candidate():
    d = Dictionary({"divine": "Божественная сфера", "chaos": "Сфера хаоса"})
    res = d.lookup("Бажественная сфера", 0.82)
    assert res and res[0][0] == "divine" and res[0][1] >= 0.82


def test_lookup_skips_far_lengths_but_keeps_close_typos():
    d = Dictionary(
        {
            "xophs-catalyst": "Катализатор Ксофа",
            "refined-eshs-catalyst": "Очищенный катализатор Иш",
            "refined-tuls-catalyst": "Очищенный катализатор Тул",
        }
    )
    res = d.lookup("Очищенный катализато Т", 0.88)
    assert res and res[0][0] == "refined-tuls-catalyst"
    assert d.lookup("Катализатор", 0.88) == []


def test_lookup_empty_and_unknown_return_empty_list():
    d = Dictionary({"divine": "Божественная сфера"})
    assert d.lookup("   ") == []
    assert d.lookup("Несуществующий предмет") == []


def test_extract_title_from_poe2db_html():
    html = "<html><head><title>Божественная сфера - PoE2DB, Path of Exile Wiki ru</title></head></html>"
    assert extract_title(html) == "Божественная сфера"
    assert extract_title("<title>Divine Orb - PoE2DB</title>") is None
    assert extract_title("<html></html>") is None


def test_from_files_keeps_english_names(tmp_path):
    ru = tmp_path / "ru_names.json"
    ru.write_text(
        '{"items": {"zarokhs-temporalis": {"name_en": "Zarokh\'s Reliquary Key: Temporalis", '
        '"name_ru": "Ключ от Реликвария Зарока: Темпоралис"}}}',
        encoding="utf-8",
    )
    d = Dictionary.from_files(ru)
    assert d.name_ru("zarokhs-temporalis") == "Ключ от Реликвария Зарока: Темпоралис"
    assert d.name_en("zarokhs-temporalis") == "Zarokh's Reliquary Key: Temporalis"
    assert d.name_en("missing") is None


def test_lookup_matches_english_names(tmp_path):
    ru = tmp_path / "ru_names.json"
    ru.write_text(
        '{"items": {"divine": {"name_en": "Divine Orb", "name_ru": "Божественная сфера"}, '
        '"chaos": {"name_en": "Chaos Orb", "name_ru": "Сфера хаоса"}}}',
        encoding="utf-8",
    )
    d = Dictionary.from_files(ru)
    assert d.lookup("Divine Orb") == [("divine", 1.0)]
    assert d.lookup("Chaos Orb") == [("chaos", 1.0)]
    assert d.lookup("Божественная сфера") == [("divine", 1.0)]
    res = d.lookup("Divin Orb", 0.82)
    assert res and res[0][0] == "divine"


def test_extract_title_zh_from_poe2db_html():
    html = "<html><head><title>神圣石 - 流亡2编年史, Path of Exile Wiki cn</title></head></html>"
    assert extract_title_zh(html) == "神圣石"
    assert extract_title_zh("<title>Divine Orb - PoE2DB</title>") is None
    assert extract_title_zh("<html></html>") is None


def test_from_files_loads_chinese_names_and_lookup(tmp_path):
    ru = tmp_path / "ru_names.json"
    ru.write_text(
        '{"items": {"divine": {"name_en": "Divine Orb", "name_ru": "Божественная сфера"}}}',
        encoding="utf-8",
    )
    zh = tmp_path / "zh_names.json"
    zh.write_text(
        '{"items": {"divine": {"name_en": "Divine Orb", "name_zh": "神圣石"}, '
        '"chaos": {"name_en": "Chaos Orb", "name_zh": "混沌石"}}}',
        encoding="utf-8",
    )
    d = Dictionary.from_files(ru, None, zh)
    assert d.name_zh("divine") == "神圣石"
    assert d.name_zh("chaos") == "混沌石"
    assert d.name_zh("missing") is None
    assert d.lookup("神圣石") == [("divine", 1.0)]
    assert d.lookup("混沌石") == [("chaos", 1.0)]
    assert d.name_en("chaos") == "Chaos Orb"


def test_extract_title_zh_handles_traditional_page():
    html = "<html><head><title>神聖石 - 流亡2編年史, Path of Exile Wiki tw</title></head></html>"
    assert extract_title_zh(html) == "神聖石"


def test_build_dictionary_zh_writes_names_file(tmp_path):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
    import build_dictionary

    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "prices.json").write_text(
        json.dumps({"items": {"divine": {"name_en": "Divine Orb"}}}),
        encoding="utf-8",
    )

    class Response:
        status_code = 200
        content = (
            "<html><head><title>神聖石 - 流亡2編年史, Path of Exile Wiki tw</title></head></html>"
        ).encode("utf-8")

    class Session:
        def __init__(self):
            self.urls = []

        def get(self, url, headers=None, timeout=None):
            self.urls.append(url)
            return Response()

    session = Session()
    build_dictionary.build("L", cache, session=session, sleep=lambda _: None, language="zh")
    data = json.loads((cache / "zh_names.json").read_text(encoding="utf-8"))
    assert data["items"]["divine"]["name_zh"] == "神聖石"
    assert data["items"]["divine"]["name_en"] == "Divine Orb"
    assert "icon_url" not in data["items"]["divine"]
    assert session.urls[0].startswith("https://poe2db.tw/tw/Divine_Orb")
