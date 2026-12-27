import time
from pathlib import Path
from PIL import Image
from pricelens.app import (
    MOVE_EPS,
    PriceEngine,
    can_scan_again,
    choose_anchor,
    choose_ocr_scale,
    choose_title_candidate,
    fallback_scales,
    cursor_moved,
    filter_dim_lines,
    filter_lines_in_rect,
    format_updated_at,
    hover_step,
    is_tablet_item,
    match_clipboard_item,
    match_lines,
    plate_links,
    resolve_project_root,
    scale_for_resolution,
    scan_frame,
    should_hide,
    should_hide_on_move,
    should_recognize,
    tooltip_bbox,
    update_tray_presentation,
)

TOOLTIP_GCP_LINES = [
    ("Призма камнереза", (629, 175, 233, 25)),
    ("Повышает качество камня умения", (571, 267, 347, 21)),
    ("Щёлкните правой кнопкой мыши по этому", (521, 307, 450, 22)),
    ("предмету и затем левой по камню умения, чтобы", (489, 337, 513, 21)),
]
from pricelens.overlay import format_title
from pricelens.dictionary import Dictionary

SNAP = {
    "league": "Conquerors of Wraeclast",
    "fetched_at": 0.0,
    "rates": {"chaos_per_div": 24.42, "exalted_per_div": 301.2},
    "items": {
        "divine": {"id": "divine", "name_en": "Divine Orb", "category": "Currency", "image": "", "details_id": "divine-orb", "price_div": 1.25},
        "zero": {"id": "zero", "name_en": "Zero Item", "category": "Currency", "image": "", "details_id": "zero", "price_div": 0.0},
        "chaos": {"id": "chaos", "name_en": "Chaos Orb", "category": "Currency", "image": "", "details_id": "chaos-orb", "price_div": 0.05},
    },
}


def test_is_tablet_item_is_true_only_for_tablets():
    from pricelens.item_text import parse_item_text

    tablet = parse_item_text(
        "Класс предмета: Плитки\n"
        "Редкость: Редкий\n"
        "Фантастический эдикт\n"
        "Плитка Экспедиции\n"
        "--------\n"
        "Осталось зарядов - 10\n"
    )
    ring = parse_item_text(
        "Класс предмета: Кольца\n"
        "Редкость: Редкий\n"
        "Тестовое кольцо\n"
        "Золотое кольцо\n"
        "--------\n"
        "Уровень предмета: 82\n"
    )
    assert tablet is not None and ring is not None
    assert is_tablet_item(tablet) is True
    assert is_tablet_item(ring) is False
    assert is_tablet_item(None) is False


def test_price_engine_formats_items_and_skips_unknown_and_zero(tmp_path):
    eng = PriceEngine({"league": "L", "refresh_minutes": 10}, tmp_path)
    eng.snapshot = SNAP
    assert eng.price_text("divine") == "1.25 Божественная сфера"
    assert eng.price_text("chaos") == "1.22 Сфера хаоса"
    assert eng.price_text("zero") is None
    assert eng.price_text("missing") is None
    assert eng.price_text(None) is None


def test_price_engine_prices_unique_jewels_from_unique_snapshot(tmp_path):
    eng = PriceEngine({"league": "L", "refresh_minutes": 10}, tmp_path)
    eng.snapshot = SNAP
    eng.unique_snapshot = {
        "league": "L",
        "items": {
            "pale-sovereigns-demand-diamond": {
                "name_en": "Pale Sovereign's Demand",
                "base_type": "Diamond",
                "price_div": 27.0,
                "corrupted": False,
            }
        },
    }
    assert eng.in_snapshot("unique-pale-sovereign-s-demand") is True
    assert eng.price_text("unique-pale-sovereign-s-demand") == "27 Божественная сфера"
    assert eng.plate_text("unique-pale-sovereign-s-demand") == "27 Божественная сфера"
    assert eng.in_snapshot("unique-the-adorned") is False
    assert eng.plate_text("unique-the-adorned") is None


def test_price_engine_refresh_loads_unique_prices_snapshot(tmp_path, monkeypatch):
    snap = {"league": "L", "fetched_at": 200.0, "rates": {"chaos_per_div": 1.0, "exalted_per_div": 2.0}, "items": {}}
    unique = {
        "league": "L",
        "items": {
            "pale-sovereigns-demand-diamond": {
                "name_en": "Pale Sovereign's Demand",
                "base_type": "Diamond",
                "price_div": 27.0,
                "corrupted": False,
            }
        },
    }
    monkeypatch.setattr("pricelens.app.get_prices", lambda *a, **k: snap)
    monkeypatch.setattr("pricelens.app.get_unique_prices", lambda *a, **k: unique)
    eng = PriceEngine({"league": "L", "refresh_minutes": 10}, tmp_path)
    assert eng._refresh() is True
    assert eng.unique_snapshot is unique
    assert eng.price_text("unique-pale-sovereign-s-demand") == "27 Божественная сфера"


def test_price_engine_uses_selected_game_language(tmp_path):
    ru = PriceEngine({"league": "L", "refresh_minutes": 10, "game_language": "ru"}, tmp_path)
    en = PriceEngine({"league": "L", "refresh_minutes": 10, "game_language": "en"}, tmp_path)
    ru.snapshot = SNAP
    en.snapshot = SNAP
    assert ru.price_text("divine") == "1.25 Божественная сфера"
    assert en.price_text("divine") == "1.25 Divine Orb"
    assert ru.plate_data()["links"][0] == "1 Божественная сфера = 24.42 Сферы хаоса"
    assert en.plate_data()["links"][0] == "1 Divine Orb = 24.42 Chaos Orbs"
    en.config["game_language"] = "ru"
    assert en.price_text("divine") == "1.25 Божественная сфера"


def test_price_engine_chinese_names_prices_and_plate(tmp_path):
    eng = PriceEngine({"league": "L", "refresh_minutes": 10, "game_language": "zh"}, tmp_path)
    eng.snapshot = SNAP
    eng.dictionary = Dictionary(
        {"zarokhs-temporalis": "Ключ от Реликвария Зарока: Темпоралис"},
        names_en={"divine": "Divine Orb"},
        names_zh={"divine": "神聖石", "zarokhs-temporalis": "扎洛卡的聖物廳鑰匙：抗衡黑暗"},
    )
    assert eng.language() == "zh"
    assert eng.price_text("divine") == "1.25 神聖石"
    assert eng.price_text("chaos") == "1.22 混沌石"
    assert eng.plate_text("divine") == "1.25 神聖石"
    assert eng.plate_text("zarokhs-temporalis") == "未找到價格"
    assert eng.name("divine") == "神聖石"
    assert eng.name("chaos") == "Chaos Orb"
    assert eng.name("zarokhs-temporalis") == "扎洛卡的聖物廳鑰匙：抗衡黑暗"
    assert eng.plate_data()["links"][0] == "1 神聖石 = 24.42 混沌石"


def test_price_engine_returns_english_name_and_combined_title(tmp_path):
    eng = PriceEngine({"league": "L", "refresh_minutes": 10}, tmp_path)
    eng.snapshot = SNAP
    assert eng.name_en("divine") == "Divine Orb"
    assert eng.name_en("missing") is None
    assert eng.name_en(None) is None
    assert format_title(eng.name_en("divine"), "Божественная сфера") == "Divine Orb\nБожественная сфера"
    assert format_title(None, "Божественная сфера") == "Божественная сфера"


def test_plate_data_returns_source_league_and_rates(tmp_path):
    eng = PriceEngine({"league": "L", "refresh_minutes": 10}, tmp_path)
    eng.snapshot = SNAP
    plate = eng.plate_data()
    assert plate["detail"] == "Conquerors of Wraeclast"
    assert plate["links"] == [
        "1 Божественная сфера = 24.42 Сферы хаоса",
        "1 Сфера хаоса = 12.33 Сферы возвышения",
    ]


def test_price_currency_matches_displayed_unit(tmp_path):
    eng = PriceEngine({"league": "L", "refresh_minutes": 10}, tmp_path)
    snap = {
        **SNAP,
        "items": {
            **SNAP["items"],
            "low": {"id": "low", "name_en": "Low Item", "category": "Currency", "image": "", "details_id": "low", "price_div": 0.01},
        },
    }
    eng.snapshot = snap
    assert eng.price_currency("divine") == "divine"
    assert eng.price_currency("chaos") == "chaos"
    assert eng.price_currency("low") == "exalted"
    assert eng.price_currency("zero") is None
    assert eng.price_currency("missing") is None
    assert eng.price_currency(None) is None


def test_plate_data_without_rates_or_league_returns_empty_links(tmp_path):
    eng = PriceEngine({"league": "", "refresh_minutes": 10}, tmp_path)
    assert eng.plate_data() == {"detail": "", "links": [], "fetched_at": 0.0}


def test_plate_text_returns_unknown_price_for_known_item_without_price(tmp_path):
    eng = PriceEngine({"league": "L", "refresh_minutes": 10}, tmp_path)
    eng.snapshot = SNAP
    eng.dictionary = Dictionary({"zarokhs-temporalis": "Ключ от Реликвария Зарока: Темпоралис"})
    assert eng.plate_text("divine") == "1.25 Божественная сфера"
    assert eng.plate_text("zarokhs-temporalis") == "Цена не найдена"
    assert eng.plate_text("zero") == "Цена не найдена"
    assert eng.plate_text("missing") is None
    assert eng.plate_text(None) is None
    eng.config["game_language"] = "en"
    assert eng.plate_text("divine") == "1.25 Divine Orb"
    assert eng.plate_text("zarokhs-temporalis") == "Price not found"
    assert eng.plate_text("zero") == "Price not found"


def test_cursor_moved_ignores_jitter_below_threshold():
    assert cursor_moved(None, (100, 100)) is True
    assert cursor_moved((100, 100), (103, 103)) is False
    assert cursor_moved((100, 100), (100 + MOVE_EPS, 100)) is False
    assert cursor_moved((100, 100), (100 + MOVE_EPS + 1, 100)) is True


def test_should_hide_on_move_uses_manhattan_distance():
    assert should_hide_on_move(False, (200, 200), (100, 100)) is False
    assert should_hide_on_move(True, (200, 200), None) is False
    assert should_hide_on_move(True, (112, 112), (100, 100), 24) is False
    assert should_hide_on_move(True, (113, 112), (100, 100), 24) is True
    assert should_hide_on_move(True, (100, 130), (100, 100), 24) is True


def test_can_scan_again_requires_movement_or_limited_retries():
    assert can_scan_again(False, False, 0, 0, 250) is True
    assert can_scan_again(True, False, 0, 100, 250) is False
    assert can_scan_again(True, False, 0, 250, 250) is True
    assert can_scan_again(True, False, 8, 5000, 250) is False
    assert can_scan_again(True, True, 0, 5000, 250) is False


def test_hover_step_does_not_scan_while_cursor_moves_and_hides_far_away():
    state = {}
    assert hover_step(state, (100, 100), 0) == ("move", True)
    assert state.get("scanned_pos") is None
    assert hover_step(state, (140, 100), 60) == ("move", True)
    assert state["cursor"] == (140, 100)
    state["shown"] = True
    state["shown_pos"] = (140, 100)
    state["plate_cursor"] = (140, 100)
    assert hover_step(state, (150, 100), 120) == ("move", True)
    assert state["shown"] is True
    assert hover_step(state, (180, 100), 180) == ("hide", True)
    assert state["shown"] is False and state["shown_pos"] is None


def test_hover_step_shows_after_tooltip_delay_with_fast_retries():
    state = {}
    cursor = (100, 100)
    tooltip_delay = 350
    t = 0.0
    shown_at = None
    scans = 0
    while t <= 3000:
        action, fast = hover_step(state, cursor, t, settle_ms=50, hide_distance=24, retry_ms=100)
        if action == "scan":
            scans += 1
            if t >= tooltip_delay:
                state["shown"] = True
                state["shown_pos"] = cursor
                state["attempts"] = 0
                shown_at = t
                break
        t += 60
    assert shown_at is not None and shown_at <= 450
    assert scans <= 4

    state = {}
    t = 0.0
    scans = 0
    while t <= 5000:
        action, _fast = hover_step(state, cursor, t, settle_ms=100, retry_ms=250)
        if action == "scan":
            scans += 1
        t += 60
    assert scans == 8


def test_default_hover_delay_fits_within_040s():
    from pricelens.config import DEFAULTS

    state = {}
    cursor = (100, 100)
    t = 0.0
    shown_at = None
    while t <= 1000:
        action, _fast = hover_step(
            state,
            cursor,
            t,
            settle_ms=DEFAULTS["hover_settle_ms"],
            retry_ms=DEFAULTS["retry_ms"],
        )
        if action == "scan" and t >= 350:
            shown_at = t
            break
        t += 20
    assert shown_at is not None and shown_at <= 400


def test_scan_frame_falls_back_to_other_scale_when_primary_misses():
    d = Dictionary({"gcp": "Призма камнереза"})
    calls = []

    def fake_ocr(frame, language, scale):
        calls.append(scale)
        if abs(scale - 1.25) < 1e-6:
            return TOOLTIP_GCP_LINES
        return [("12/20", (801, 225, 53, 23))]

    found, lines = scan_frame(object(), "ru", 1.0, d, 0.88, ocr_fn=fake_ocr)
    assert found == ("gcp", TOOLTIP_GCP_LINES[0][1])
    assert calls == [1.0, 1.5, 1.25]

    calls.clear()
    found, lines = scan_frame(object(), "ru", 1.25, d, 0.88, ocr_fn=fake_ocr)
    assert found == ("gcp", TOOLTIP_GCP_LINES[0][1])
    assert calls == [1.25]

    def empty_ocr(frame, language, scale):
        calls.append(scale)
        return []

    calls.clear()
    assert scan_frame(object(), "ru", 1.25, d, 0.88, ocr_fn=empty_ocr) == (None, [])
    assert calls == [1.25, 1.5, 1.0]


def test_scan_frame_falls_back_to_1_5_scale_for_greater_regal_orb():
    d = Dictionary({"greater-regal-orb": "Большая сфера царей"})
    lines = [
        ("Большая сфера царей", (160, 46, 275, 25)),
        ("Улучшает волшебный предмет до редкого", (78, 167, 437, 21)),
        ("Щёлкните правой кнопкой мыши по этому предмету", (80, 200, 430, 21)),
    ]
    calls = []

    def fake_ocr(frame, language, scale):
        calls.append(scale)
        return lines if abs(scale - 1.5) < 1e-6 else []

    found, _kept = scan_frame(object(), "ru", 1.25, d, 0.88, ocr_fn=fake_ocr)
    assert found == ("greater-regal-orb", (160, 46, 275, 25))
    assert calls == [1.25, 1.5]


def test_choose_title_candidate_prefers_centered_tooltip_over_stash_labels():
    d = Dictionary(
        {
            "mirror": "Зеркало Каландры",
            "artificers-shard": "Осколок астромантии",
            "hinekoras-lock": "Прядь Хинекоры",
            "greater-regal-orb": "Большая сфера царей",
        }
    )
    lines = [
        ("Зеркало Каландры", (540, 220, 230, 26)),
        ("Создаёт зеркальную копию предмета", (460, 270, 390, 27)),
        ("Щёлкните правой кнопкой мыши по этому", (404, 311, 500, 24)),
        ("предмету, чтобы создать его зеркальную копию.", (404, 341, 502, 23)),
        ("Зеркало Каландрь", (566, 480, 169, 20)),
        ("Осколок астромантии", (567, 759, 205, 20)),
        ("Прядь Хинекоры", (271, 481, 155, 19)),
        ("Большая сфера царей", (271, 166, 204, 19)),
    ]
    assert choose_title_candidate(lines, d, 0.88) == ("mirror", (540, 220, 230, 26))


def test_choose_title_candidate_accepts_tooltip_with_body_clipped_by_frame_edge():
    d = Dictionary({"sovereign-alloy": "Державный сплав", "void-flux": "Пустотный расплав"})
    lines = [
        ("Державный сплав (1)", (499, 270, 214, 24)),
        ("Пустотный расплав (1)", (485, 378, 230, 24)),
        ("Державный сплав", (1186, 125, 222, 26)),
        ("Удаляет случайное свойство и усиливает редкий предмет, наделяя", (801, 175, 685, 21)),
        ("Оружие: (20-30)% усиление эффекта размещенньп", (967, 232, 533, 23)),
        ("Доспехи: (24-30)% увеличение рунического б", (1021, 262, 479, 24)),
        ("Бижутерия или пояс: повышение значений добавленны", (829, 293, 671, 22)),
        ("чтобы использовать.", (1192, 363, 205, 17)),
    ]
    assert choose_title_candidate(lines, d, 0.88) is None
    assert choose_title_candidate(lines, d, 0.88, frame_width=1500) == (
        "sovereign-alloy",
        (1186, 125, 222, 26),
    )

    class Frame:
        width = 1500

    found, _kept = scan_frame(Frame(), "ru", 1.25, d, 0.88, ocr_fn=lambda *_: lines)
    assert found == ("sovereign-alloy", (1186, 125, 222, 26))


def test_choose_title_candidate_ignores_left_clipped_tooltip_body():
    d = Dictionary({"sovereign-alloy": "Державный сплав"})
    lines = [
        ("Державный сплав", (30, 125, 222, 26)),
        ("...ное свойство и усиливает редкий предмет, наделяя", (0, 175, 320, 21)),
        ("...ение эффекта размещенных предметов", (0, 232, 280, 23)),
    ]
    assert choose_title_candidate(lines, d, 0.88) is None
    assert choose_title_candidate(lines, d, 0.88, frame_width=1500) == (
        "sovereign-alloy",
        (30, 125, 222, 26),
    )


def test_choose_title_candidate_ignores_stash_labels_without_tooltip():
    d = Dictionary({"mirror": "Зеркало Каландры", "hinekoras-lock": "Прядь Хинекоры"})
    lines = [
        ("Прядь Хинекоры", (271, 481, 155, 19)),
        ("Зеркало Каландрь", (566, 480, 169, 20)),
    ]
    assert choose_title_candidate(lines, d, 0.88) is None


def test_choose_title_candidate_rejects_stash_label_with_single_coincidental_line():
    d = Dictionary({"origin-core": "Ядро истока"})
    lines = [
        ("Ядро истока", (1189, 430, 115, 19)),
        (")еликва9НИ знали было выбора", (980, 581, 530, 26)),
    ]
    assert choose_title_candidate(lines, d, 0.88) is None


def test_choose_title_candidate_prefers_tooltip_under_aligned_list_label():
    d = Dictionary(
        {
            "xophs-catalyst": "Катализатор Ксофа",
            "uul-netols-catalyst": "Катализатор Уул-Нетол",
            "eshs-catalyst": "Катализатор Иш",
            "refined-eshs-catalyst": "Очищенный катализатор Иш",
            "refined-tuls-catalyst": "Очищенный катализатор Тул",
            "chayulas-catalyst": "Катализатор Чаюлы",
        }
    )
    lines = [
        ("Катализатор Иш", (260, 230, 148, 19)),
        ("Катализатор Ксофа", (557, 167, 178, 19)),
        ("Катализатор Уул-Нетол", (557, 230, 212, 19)),
        ("катализатор", (557, 121, 110, 15)),
        ("Очищенный катализатор Иш", (466, 280, 357, 26)),
        ("Повышает качество, улучшая свойства молнии самоцвета", (349, 331, 476, 28)),
        ("Заменяет другие виды качества", (483, 360, 322, 23)),
        ("Щёлкните правой кнопкой мыши по этому предмету,", (322, 401, 642, 30)),
        ("затем левой по самоцвету, чтобы использовать", (324, 430, 202, 19)),
        ("катализатор", (854, 372, 104, 14)),
        ("Очищенный", (853, 468, 112, 18)),
        ("катализатор Чаюлы", (853, 494, 180, 20)),
        ("Очищенный", (556, 468, 112, 18)),
    ]
    assert choose_title_candidate(lines, d, 0.88) == (
        "refined-eshs-catalyst",
        (466, 280, 357, 26),
    )


def test_choose_title_candidate_does_not_let_list_label_steal_tooltip_body():
    d = Dictionary({"xophs-catalyst": "Катализатор Ксофа", "mirror": "Зеркало Каландры"})
    lines = [
        ("Катализатор Ксофа", (557, 167, 178, 19)),
        ("Зеркало Каландры", (466, 280, 357, 26)),
        ("Создаёт зеркальную копию предмета", (483, 330, 322, 23)),
        ("Щёлкните правой кнопкой мыши по этому предмету,", (322, 371, 642, 30)),
    ]
    assert choose_title_candidate(lines, d, 0.88) == ("mirror", (466, 280, 357, 26))


def test_choose_title_candidate_prefers_title_over_inline_base_type_subtitle():
    d = Dictionary({"liquid-envy": "Жидкая зависть", "essence-of-the-abyss": "Сущность Бездны"})
    lines = [
        ("Жидкая зависть", (554, 432, 192, 23)),
        ("Сущность Бездны", (562, 466, 162, 18)),
        ("Удаляет случайное свойство и усиливает редкий базовый самоцвет,", (300, 482, 700, 22)),
        ("наделяя его новым гарантированным ремесленным свойством", (327, 511, 648, 21)),
        ("Жидкая зависть", (513, 809, 191, 20)),
        ("Сущность Бездны", (484, 910, 150, 18)),
    ]
    assert choose_title_candidate(lines, d, 0.88) == ("liquid-envy", (554, 432, 192, 23))


def test_choose_title_candidate_recognizes_misread_key_title():
    d = Dictionary({"zarokhs-temporalis": "Ключ от Реликвария Зарока: Темпоралис"})
    lines = [
        ("ю1юч от Реликвария Зарока: Темпоралис", (1021, 530, 514, 26)),
        ("ени знали пращу, было выбора", (1047, 581, 463, 26)),
        ("Спустя поколения, быть может, однажды,", (1065, 610, 426, 21)),
        ("Можно использовать один раз.", (1115, 738, 325, 21)),
        ("Ядро истока", (1189, 430, 115, 19)),
    ]
    assert choose_title_candidate(lines, d, 0.88) == ("zarokhs-temporalis", (1021, 530, 514, 26))


def test_scan_frame_ignores_own_plate_lines_and_picks_tooltip_title():
    d = Dictionary({"mirror": "Зеркало Каландры", "greater-regal-orb": "Большая сфера царей"})
    lines = [
        ("Greater Regal 0rb - Большая сфера царей", (10, 20, 340, 18)),
        ("poe.ninja - Conquerors of Wraeclast", (10, 80, 210, 13)),
        ("Зеркало Каландры", (140, 220, 230, 26)),
        ("Создаёт зеркальную копию предмета", (60, 270, 390, 27)),
        ("Щёлкните правой кнопкой мыши по этому", (4, 311, 500, 24)),
        ("Зеркало Каландрь", (166, 480, 169, 20)),
        ("Большая сфера царей", (271, 166, 204, 19)),
    ]
    found, kept = scan_frame(object(), "ru", 1.25, d, 0.88, ocr_fn=lambda *_: lines, own_rect=(0, 0, 400, 150))
    assert found == ("mirror", (140, 220, 230, 26))
    assert all("poe.ninja" not in text for text, _bbox in kept)


def test_scan_frame_without_tooltip_returns_none_for_stash_labels():
    d = Dictionary({"mirror": "Зеркало Каландры"})
    lines = [("Зеркало Каландрь", (166, 480, 169, 20)), ("Прядь Хинекоры", (271, 481, 155, 19))]
    assert scan_frame(object(), "ru", 1.25, d, 0.88, ocr_fn=lambda *_: lines) == (None, lines)


def test_filter_lines_in_rect_drops_own_plate_lines_only():
    lines = [
        ("Greater Regal 0rb - Большая сфера царей", (10, 20, 340, 18)),
        ("poe.ninja - Conquerors of Wraeclast", (10, 80, 210, 13)),
        ("Зеркало Каландры", (140, 220, 230, 26)),
    ]
    kept = filter_lines_in_rect(lines, (0, 0, 400, 150))
    assert kept == [("Зеркало Каландры", (140, 220, 230, 26))]


def test_filter_dim_lines_drops_text_seen_through_translucent_tooltip():
    img = Image.new("RGB", (400, 120), (30, 28, 24))
    bright = Image.new("RGB", (160, 20), (30, 28, 24))
    for px in range(0, 160, 4):
        for py in range(4, 16):
            bright.putpixel((px, py), (254, 254, 254))
    dim = Image.new("RGB", (160, 18), (30, 28, 24))
    for px in range(0, 160, 4):
        for py in range(4, 14):
            dim.putpixel((px, py), (69, 69, 69))
    img.paste(dim, (100, 30))
    img.paste(bright, (100, 60))
    lines = [
        ("Сущность Бездны", (100, 30, 160, 18)),
        ("Разбавленная жидкая вина", (100, 60, 160, 20)),
    ]
    assert filter_dim_lines(img, lines) == [("Разбавленная жидкая вина", (100, 60, 160, 20))]


def test_choose_title_candidate_prefers_title_over_dim_line_under_translucent_tooltip():
    d = Dictionary({"diluted-liquid-guilt": "Разбавленная жидкая вина", "essence-of-the-abyss": "Сущность Бездны"})
    lines = [
        ("Разбавленная жидкая вина", (473, 106, 330, 24)),
        ("Сущность Бездны", (550, 204, 162, 18)),
        ("даляет случайное свойство и усиливает редкий базовый самоцвет,", (300, 156, 687, 22)),
        ("наделяя его новым гарантированным ремесленным свойством", (314, 185, 648, 22)),
        ("Рубин: (8-12)% увеличение урона от огня", (422, 242, 432, 24)),
        ("Сапфир: (8-12)% увеличение урона от холода", (420, 273, 430, 23)),
        ("Можно использовать у Увядшей ивы, чтобы зачаровать амулеты", (307, 345, 662, 22)),
        ("значимым пассивным умением.", (475, 379, 323, 16)),
        ("Щёлкните правой кнопкой мыши по этому предмету и затем", (320, 405, 637, 21)),
        ("левой по редкому самоцвету, чтобы использовать.", (375, 434, 522, 21)),
    ]
    assert choose_title_candidate(lines, d, 0.88) == ("essence-of-the-abyss", (550, 204, 162, 18))
    img = Image.new("RGB", (1100, 500), (30, 28, 24))
    for text, (x, y, w, h) in lines:
        color = (69, 69, 69) if text == "Сущность Бездны" else (254, 254, 254)
        for px in range(x + 1, x + w, 3):
            for py in range(y + 3, y + h - 3):
                img.putpixel((px, py), color)
    kept = filter_dim_lines(img, lines)
    assert all(text != "Сущность Бездны" for text, _bbox in kept)
    assert choose_title_candidate(kept, d, 0.88) == ("diluted-liquid-guilt", (473, 106, 330, 24))


def test_should_recognize_only_on_new_rect_or_timeout():
    r1 = (10, 10, 100, 50)
    r2 = (20, 10, 100, 50)
    assert should_recognize(None, 0, r1, 1000, 400) is True
    assert should_recognize(r1, 1000, r1, 1200, 400) is False
    assert should_recognize(r1, 1000, r1, 1400, 400) is True
    assert should_recognize(r1, 1000, r2, 1010, 400) is True


def test_should_hide_only_after_absence_timeout_when_shown():
    assert should_hide(True, 1000, 1200, 250) is False
    assert should_hide(True, 1000, 1250, 250) is True
    assert should_hide(False, 0, 9999, 250) is False


def test_match_lines_returns_item_and_bbox_for_title_line():
    d = Dictionary({"chance": "Сфера удачи"})
    lines = [
        ("90 FPS", (0, 8, 55, 13)),
        ("Сфера удачи", (468, 72, 160, 26)),
        ("Для разделения щёлкните мышкой с зажатой клавишей SHIFT.", (225, 263, 645, 22)),
    ]
    found = match_lines(lines, d, 0.88)
    assert found == ("chance", (468, 72, 160, 26))


def test_match_lines_returns_none_for_noise_and_background_labels():
    d = Dictionary({"eshs-catalyst": "Катализатор Иш", "chance": "Сфера удачи"})
    lines = [
        ("Катализаторы", (951, 352, 139, 21)),
        ("90 FPS", (0, 8, 55, 13)),
    ]
    assert match_lines(lines, d, 0.88) is None
    assert match_lines([], d, 0.88) is None


def test_tooltip_bbox_expands_title_to_nearby_body_lines_only():
    title = (468, 72, 160, 26)
    lines = [
        ("Размер стопки:", (444, 123, 155, 21)),
        ("2/10", (609, 122, 42, 23)),
        ("Непредсказуемым образом либо улучшает обычный предмет до уникального", (28, 165, 1038, 21)),
        ("18", (951, 759, 20, 18)),
    ]
    assert tooltip_bbox(title, lines) == (28, 72, 1038, 114)


def test_resolve_project_root_non_frozen_uses_source_root(tmp_path):
    assert resolve_project_root(False, tmp_path / "exe", tmp_path / "src") == tmp_path / "src"


def test_resolve_project_root_frozen_uses_exe_dir_with_config(tmp_path):
    exe_dir = tmp_path / "releases"
    exe_dir.mkdir()
    (exe_dir / "config.json").write_text("{}", encoding="utf-8")
    assert resolve_project_root(True, exe_dir, tmp_path) == exe_dir


def test_resolve_project_root_frozen_falls_back_to_parent_with_cache(tmp_path):
    exe_dir = tmp_path / "releases"
    exe_dir.mkdir()
    (tmp_path / "cache").mkdir()
    assert resolve_project_root(True, exe_dir, tmp_path) == tmp_path


def test_resolve_project_root_frozen_without_data_uses_exe_dir(tmp_path):
    exe_dir = tmp_path / "solo"
    exe_dir.mkdir()
    assert resolve_project_root(True, exe_dir, tmp_path) == exe_dir


def test_resolve_project_root_frozen_searches_grandparent_for_data(tmp_path):
    exe_dir = tmp_path / "releases" / "PriceLens-v0.1.1"
    exe_dir.mkdir(parents=True)
    (tmp_path / "config.json").write_text("{}", encoding="utf-8")
    assert resolve_project_root(True, exe_dir, tmp_path / "src") == tmp_path


def test_choose_anchor_freezes_position_while_same_item_and_title_do_not_jump():
    title = (468, 72, 160, 26)
    anchor = (28, 72, 1038, 289)
    assert choose_anchor(False, None, None, None, "chance", title, anchor) == (title, anchor)
    assert choose_anchor(True, "chance", title, anchor, "chance", (471, 74, 158, 26), (31, 73, 1010, 280)) == (
        title,
        anchor,
    )
    assert choose_anchor(True, "chance", title, anchor, "divine", (500, 100, 160, 26), (60, 100, 900, 260)) == (
        (500, 100, 160, 26),
        (60, 100, 900, 260),
    )
    assert choose_anchor(True, "chance", title, anchor, "chance", (700, 400, 160, 26), (260, 400, 1000, 280)) == (
        (700, 400, 160, 26),
        (260, 400, 1000, 280),
    )
    assert choose_anchor(False, "chance", title, anchor, "chance", (468, 72, 160, 26), (40, 72, 1000, 280)) == (
        (468, 72, 160, 26),
        (40, 72, 1000, 280),
    )


def test_plate_links_appends_updated_time():
    ts = time.mktime((2026, 12, 22, 12, 40, 0, 0, 0, -1))
    assert format_updated_at(ts) == "12:40"
    assert format_updated_at(0) == ""
    assert format_updated_at(None) == ""
    assert format_updated_at("bad") == ""
    assert plate_links(["rate1", "rate2"], ts) == ["rate1", "rate2", 'Прайс обновлен - "12:40"']
    assert plate_links(["rate1"], 0) == ["rate1"]
    assert plate_links(["rate1"], ts, "en") == ["rate1", 'Prices updated - "12:40"']
    assert plate_links(["rate1"], ts, "zh") == ["rate1", '價格已更新 - "12:40"']


def test_price_engine_refresh_now_bypasses_cache_and_updates_snapshot(tmp_path, monkeypatch):
    calls = []
    new_snap = {
        "league": "L",
        "fetched_at": 200.0,
        "rates": {"chaos_per_div": 1.0, "exalted_per_div": 2.0},
        "items": {"a": {"id": "a"}},
    }

    def fake_get_prices(league, cache_dir, refresh_minutes=10, **kwargs):
        calls.append(refresh_minutes)
        return new_snap

    monkeypatch.setattr("pricelens.app.get_prices", fake_get_prices)
    monkeypatch.setattr(
        "pricelens.app.get_unique_prices", lambda *a, **k: {"league": "L", "items": {}}, raising=False
    )
    eng = PriceEngine({"league": "L", "refresh_minutes": 10}, tmp_path)
    eng.snapshot = {"league": "L", "fetched_at": 100.0, "rates": {}, "items": {}}
    assert eng.refresh_now() is True
    assert calls == [0]
    assert eng.snapshot is new_snap
    assert eng.plate_data()["fetched_at"] == 200.0


def test_price_engine_refresh_now_returns_false_when_prices_not_updated(tmp_path, monkeypatch):
    old = {"league": "L", "fetched_at": 100.0, "rates": {}, "items": {}}
    monkeypatch.setattr("pricelens.app.get_prices", lambda *a, **k: old)
    eng = PriceEngine({"league": "L", "refresh_minutes": 10}, tmp_path)
    eng.snapshot = old
    assert eng.refresh_now() is False
    assert eng.snapshot is old


def test_price_engine_price_helpers_use_snapshot_rates(tmp_path):
    eng = PriceEngine({"league": "L", "refresh_minutes": 10}, tmp_path)
    eng.snapshot = {
        "league": "L",
        "fetched_at": 100.0,
        "rates": {"chaos_per_div": 20.0, "exalted_per_div": 300.0},
        "items": {},
    }
    assert eng.price_text_div(3.0) == "3 Божественная сфера"
    assert eng.price_text_div(0.5) == "10 Сфера хаоса"
    assert eng.price_currency_div(3.0) == "divine"
    assert eng.price_currency_div(0.5) == "chaos"
    assert eng.price_currency_div(0.01) == "exalted"
    assert eng.price_currency_div(None) is None


def test_price_engine_price_helpers_return_none_without_rates(tmp_path):
    eng = PriceEngine({"league": "L", "refresh_minutes": 10}, tmp_path)
    assert eng.price_text_div(1.0) is None
    assert eng.price_currency_div(1.0) == "divine"


def test_price_engine_set_league_resets_snapshot_and_updates_config(tmp_path):
    cfg = {"league": "L", "refresh_minutes": 10}
    eng = PriceEngine(cfg, tmp_path)
    eng.snapshot = {
        "league": "L",
        "fetched_at": 100.0,
        "rates": {"chaos_per_div": 24.0, "exalted_per_div": 300.0},
        "items": {"a": {"id": "a", "price_div": 1.0}},
    }
    assert eng.set_league("Standard") is True
    assert eng.league == "Standard"
    assert cfg["league"] == "Standard"
    assert eng.snapshot == {
        "league": "Standard",
        "fetched_at": 0.0,
        "rates": {"chaos_per_div": 0.0, "exalted_per_div": 0.0},
        "items": {},
    }
    assert eng.plate_data()["detail"] == "Standard"
    assert eng.set_league("Standard") is False
    assert eng.set_league("") is False
    assert eng.set_league("  ") is False


def test_update_tray_presentation_states():
    from pricelens.updater import UpdateInfo

    info = UpdateInfo(version="0.2.0", tag="v0.2.0", asset_url="https://x/a.zip", asset_name="a.zip")
    assert update_tray_presentation({"status": "idle"}) == {"version": None, "status_text": "", "busy": False}
    assert update_tray_presentation({"status": "checking", "latest": info}) == {
        "version": "0.2.0",
        "status_text": "Проверяю обновления…",
        "busy": True,
    }
    assert update_tray_presentation({"status": "available", "latest": info}) == {
        "version": "0.2.0",
        "status_text": "",
        "busy": False,
    }
    downloading = update_tray_presentation({"status": "downloading", "latest": info})
    assert downloading["busy"] is True and "0.2.0" in downloading["status_text"]
    applying = update_tray_presentation({"status": "applying", "latest": info})
    assert applying["busy"] is True and applying["status_text"] == "Установка обновления…"
    error = update_tray_presentation({"status": "error", "latest": info, "error": "disk full"})
    assert error["busy"] is False and "disk full" in error["status_text"]
    long_error = update_tray_presentation({"status": "error", "error": "x" * 200})
    assert len(long_error["status_text"]) <= 90


def test_scale_for_resolution_grows_on_smaller_screens():
    assert scale_for_resolution(1080) == 1.67
    assert scale_for_resolution(1440) == 1.25
    assert scale_for_resolution(2160) == 1.0
    assert scale_for_resolution(900) == 1.7
    assert scale_for_resolution(0) == 1.25
    assert scale_for_resolution(1440, width=3440) == 1.25
    assert scale_for_resolution(1080, width=1920) == 1.67


def test_choose_ocr_scale_respects_manual_override():
    assert choose_ocr_scale({}, 1920, 1080) == 1.67
    assert choose_ocr_scale({"ocr_scale_auto": True, "ocr_scale": 1.25}, 1920, 1080) == 1.67
    assert choose_ocr_scale({"ocr_scale_auto": False, "ocr_scale": 1.1}, 1920, 1080) == 1.1


def test_fallback_scales_for_1080p_start_near_auto_scale():
    assert fallback_scales(1.67) == [1.7, 1.42, 1.0]
    assert fallback_scales(1.25) == [1.5, 1.0]
    assert fallback_scales(1.0) == [1.5, 1.25]


def test_scan_frame_uses_auto_scales_for_1080p():
    d = Dictionary({"gcp": "Призма камнереза"})
    calls = []

    def fake_ocr(frame, language, scale):
        calls.append(scale)
        return TOOLTIP_GCP_LINES if abs(scale - 1.7) < 1e-6 else []

    found, _lines = scan_frame(object(), "ru", 1.67, d, 0.88, ocr_fn=fake_ocr)
    assert found == ("gcp", TOOLTIP_GCP_LINES[0][1])
    assert calls == [1.67, 1.7]


def test_match_clipboard_item_finds_soul_core_and_idol_by_name_only():
    d = Dictionary(
        {
            "soul-core-of-azcapa": "Ядро душ Азкапы",
            "idol-of-alira": "Идол Алиры",
            "exalted": "Сфера возвышения",
        },
        names_en={
            "soul-core-of-azcapa": "Soul Core of Azcapa",
            "idol-of-alira": "Idol of Alira",
        },
    )
    soul_core = (
        "Класс предмета: Сфера душ\n"
        "Редкость: Валюта\n"
        "Ядро душ Азкапы\n"
        "--------\n"
        "Размер стопки: 1/20\n"
    )
    idol = (
        "Item Class: Idols\n"
        "Rarity: Currency\n"
        "Idol of Alira\n"
        "--------\n"
        "Stack Size: 1/10\n"
    )
    assert match_clipboard_item(soul_core, d, 0.88) == "soul-core-of-azcapa"
    assert match_clipboard_item(idol, d, 0.88) == "idol-of-alira"


def test_quick_scan_log_name_formats_item_names():
    from pricelens.app import quick_scan_log_name
    from pricelens.item_text import parse_item_text

    rare = parse_item_text(
        "Класс предмета: Кольца\nРедкость: Редкий\nГибельный вихрь\nЗолотое кольцо\n"
    )
    assert quick_scan_log_name(rare) == "Гибельный вихрь (Золотое кольцо)"
    gem = parse_item_text("Класс предмета: Камни умений\nРедкость: Камень\nВеризиевые проявления\n")
    assert quick_scan_log_name(gem) == "Веризиевые проявления"
    assert quick_scan_log_name(None, "Сфера возвышения") == "Сфера возвышения"


def test_match_clipboard_item_ignores_unknown_and_mod_items():
    d = Dictionary({"exalted": "Сфера возвышения"})
    rare = (
        "Класс предмета: Кольца\n"
        "Редкость: Редкий\n"
        "Гибельный вихрь\n"
        "Золотое кольцо\n"
        "--------\n"
        "+70 к максимуму здоровья\n"
    )
    assert match_clipboard_item(rare, d, 0.88) is None
    assert match_clipboard_item("", d, 0.88) is None
    assert match_clipboard_item("просто текст", d, 0.88) is None


def test_engine_set_refresh_minutes_updates_state_and_config(tmp_path):
    cfg = {"league": "L", "refresh_minutes": 10}
    eng = PriceEngine(cfg, tmp_path)
    assert eng.set_refresh_minutes(0) is True
    assert eng.refresh_minutes == 0
    assert cfg["refresh_minutes"] == 0
    assert eng.set_refresh_minutes(0) is False
    assert eng.set_refresh_minutes("15") is True
    assert eng.refresh_minutes == 15
    assert eng.set_refresh_minutes("abc") is False
    assert eng.refresh_minutes == 15
    assert eng.set_refresh_minutes(-5) is True
    assert eng.refresh_minutes == 0
