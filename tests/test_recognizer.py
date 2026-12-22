import numpy as np
import cv2
import pytest
from PIL import Image, ImageDraw, ImageFont

from pricelens.dictionary import Dictionary
from pricelens.recognizer import icon_similarity, identify_title, ocr_text, resolve_ocr_language


def _circle(color, shape=120):
    img = np.zeros((shape, shape, 3), dtype=np.uint8)
    cv2.circle(img, (shape // 2, shape // 2), shape // 3, color, -1)
    return img


def test_icon_similarity_high_for_same_and_low_for_different():
    red = _circle((0, 0, 255))
    blue = _circle((255, 0, 0))
    red_small = cv2.resize(red, (48, 48))
    assert icon_similarity(red, red) >= 0.95
    assert icon_similarity(red, red_small) >= 0.85
    assert icon_similarity(red, blue) <= 0.5


def test_identify_exact_text_without_icon():
    d = Dictionary({"divine": "Божественная сфера"})
    img = Image.new("RGB", (10, 10), "white")
    assert identify_title(img, d, ocr_fn=lambda _: "Божественная сфера") == "divine"


def test_identify_garbage_returns_none():
    d = Dictionary({"divine": "Божественная сфера"})
    img = Image.new("RGB", (10, 10), "white")
    assert identify_title(img, d, ocr_fn=lambda _: "абракадабра") is None


class AmbiguousDict:
    def lookup(self, text, threshold=0.82):
        return [("a", 0.90), ("b", 0.88)]


def test_identify_ambiguous_uses_icon(tmp_path):
    icons = tmp_path / "icons"
    icons.mkdir()
    Image.fromarray(cv2.cvtColor(_circle((0, 0, 255)), cv2.COLOR_BGR2RGB)).save(icons / "a.webp")
    Image.fromarray(cv2.cvtColor(_circle((255, 0, 0)), cv2.COLOR_BGR2RGB)).save(icons / "b.webp")
    icon_crop = cv2.cvtColor(_circle((255, 0, 0)), cv2.COLOR_BGR2RGB)
    img = Image.new("RGB", (10, 10), "white")
    assert identify_title(img, AmbiguousDict(), icons, icon_crop, ocr_fn=lambda _: "что-то") == "b"


from winrt.windows.media.ocr import OcrEngine

HAS_RU_OCR = any(l.language_tag == "ru" for l in OcrEngine.available_recognizer_languages)
HAS_EN_OCR = any(l.language_tag.lower().startswith("en") for l in OcrEngine.available_recognizer_languages)


def test_resolve_ocr_language_matches_available_tag():
    available = ["en-US", "ru"]
    assert resolve_ocr_language("en", available) == "en-US"
    assert resolve_ocr_language("en-US", available) == "en-US"
    assert resolve_ocr_language("ru", available) == "ru"
    assert resolve_ocr_language("de", available) == "de"
    assert resolve_ocr_language("ru", []) == "ru"


def test_resolve_ocr_language_prefers_traditional_chinese():
    available = ["en-US", "ru", "zh-Hans-CN", "zh-Hant-TW"]
    assert resolve_ocr_language("zh", available) == "zh-Hant-TW"
    assert resolve_ocr_language("zh", ["zh-Hans-CN"]) == "zh"
    assert resolve_ocr_language("zh", ["zh-TW"]) == "zh-TW"


@pytest.mark.skipif(not HAS_RU_OCR, reason="Windows OCR ru недоступен")
def test_ocr_reads_russian_text():
    img = Image.new("RGB", (900, 90), "white")
    draw = ImageDraw.Draw(img)
    font = ImageFont.truetype(r"C:\Windows\Fonts\arial.ttf", 40)
    draw.text((20, 20), "Божественная сфера", fill="black", font=font)
    assert "божественн" in ocr_text(img).lower()


@pytest.mark.skipif(not HAS_EN_OCR, reason="Windows OCR en недоступен")
def test_ocr_reads_english_text():
    img = Image.new("RGB", (900, 90), "white")
    draw = ImageDraw.Draw(img)
    font = ImageFont.truetype(r"C:\Windows\Fonts\arial.ttf", 40)
    draw.text((20, 20), "Divine Orb", fill="black", font=font)
    assert "divine" in ocr_text(img, language="en").lower()
