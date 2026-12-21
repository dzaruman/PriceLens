from pricelens.dictionary import Dictionary, extract_title, normalize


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
