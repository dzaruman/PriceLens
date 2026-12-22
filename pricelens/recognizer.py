from __future__ import annotations

import asyncio
from pathlib import Path

from PIL import Image

_ENGINES: dict[str, object] = {}


def resolve_ocr_language(language: str, available=None) -> str:
    code = (language or "").strip()
    if not code:
        return language
    if available is None:
        try:
            from winrt.windows.media.ocr import OcrEngine

            available = [l.language_tag for l in OcrEngine.available_recognizer_languages]
        except Exception:
            available = []
    tags = [str(tag) for tag in available if tag]
    lowered = {tag.lower(): tag for tag in tags}
    normalized = code.lower()
    if normalized in lowered:
        return lowered[normalized]
    if normalized in ("zh", "zh-hant", "zh-tw", "zh-hk") or normalized.startswith("zh-hant"):
        for prefix in ("zh-hant", "zh-tw", "zh-hk"):
            for tag in tags:
                low = tag.lower()
                if low == prefix or low.startswith(prefix + "-"):
                    return tag
        return language
    if normalized in ("zh-hans", "zh-cn", "zh-sg") or normalized.startswith("zh-hans"):
        for prefix in ("zh-hans", "zh-cn", "zh-sg"):
            for tag in tags:
                low = tag.lower()
                if low == prefix or low.startswith(prefix + "-"):
                    return tag
        return language
    base = code.lower().split("-")[0]
    if base == "zh":
        return language
    for tag in tags:
        if tag.lower().split("-")[0] == base:
            return tag
    return language


def _get_engine(language: str):
    tag = resolve_ocr_language(language)
    if tag in _ENGINES:
        return _ENGINES[tag]
    engine = None
    try:
        from winrt.windows.globalization import Language
        from winrt.windows.media.ocr import OcrEngine

        engine = OcrEngine.try_create_from_language(Language(tag))
    except Exception:
        engine = None
    _ENGINES[tag] = engine
    return engine


async def _recognize_async(engine, bitmap):
    return await engine.recognize_async(bitmap)


def _ocr_result(image: Image.Image, language: str, scale: float):
    if image is None:
        return None
    engine = _get_engine(language)
    if engine is None:
        return None
    bitmap = None
    try:
        from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
        from winrt.windows.storage.streams import DataWriter

        rgba_img = image.convert("RGBA")
        if scale and scale != 1.0:
            width = max(1, int(round(rgba_img.width * scale)))
            height = max(1, int(round(rgba_img.height * scale)))
            rgba_img = rgba_img.resize((width, height), Image.Resampling.LANCZOS)
        r, g, b, a = rgba_img.split()
        bgra = Image.merge("RGBA", (b, g, r, a)).tobytes()
        width, height = rgba_img.size
        bitmap = SoftwareBitmap(BitmapPixelFormat.BGRA8, width, height)
        writer = DataWriter()
        writer.write_bytes(bgra)
        buffer = writer.detach_buffer()
        bitmap.copy_from_buffer(buffer)
        return asyncio.run(_recognize_async(engine, bitmap))
    except Exception:
        return None
    finally:
        if bitmap is not None:
            try:
                bitmap.close()
            except Exception:
                pass


def ocr_text(image: Image.Image, language: str = "ru", scale: float = 2.0) -> str:
    result = _ocr_result(image, language, scale)
    if result is None:
        return ""
    return getattr(result, "text", "") or ""


def ocr_lines(
    image: Image.Image, language: str = "ru", scale: float = 1.0
) -> list[tuple[str, tuple[int, int, int, int]]]:
    result = _ocr_result(image, language, scale)
    if result is None:
        return []
    factor = scale if scale and scale > 0 else 1.0
    out: list[tuple[str, tuple[int, int, int, int]]] = []
    try:
        for line in getattr(result, "lines", []) or []:
            text = (getattr(line, "text", "") or "").strip()
            words = list(getattr(line, "words", []) or [])
            if not text or not words:
                continue
            xs = [w.bounding_rect.x for w in words]
            ys = [w.bounding_rect.y for w in words]
            x2 = [w.bounding_rect.x + w.bounding_rect.width for w in words]
            y2 = [w.bounding_rect.y + w.bounding_rect.height for w in words]
            x = int(round(min(xs) / factor))
            y = int(round(min(ys) / factor))
            w = int(round((max(x2) - min(xs)) / factor))
            h = int(round((max(y2) - min(ys)) / factor))
            out.append((text, (x, y, w, h)))
    except Exception:
        return out
    return out


def _to_gray_resized(rgb: np.ndarray, size: int) -> np.ndarray:
    import cv2
    import numpy as np

    arr = np.asarray(rgb)
    if arr.ndim == 2:
        gray = arr.astype(np.uint8)
    elif arr.ndim == 3 and arr.shape[2] == 4:
        gray = cv2.cvtColor(arr[:, :, :3].astype(np.uint8), cv2.COLOR_RGB2GRAY)
    elif arr.ndim == 3 and arr.shape[2] == 3:
        gray = cv2.cvtColor(arr.astype(np.uint8), cv2.COLOR_RGB2GRAY)
    else:
        gray = cv2.cvtColor(arr.astype(np.uint8), cv2.COLOR_GRAY2BGR)
        gray = cv2.cvtColor(gray, cv2.COLOR_BGR2GRAY)
    return cv2.resize(gray, (size, size), interpolation=cv2.INTER_AREA)


def _hsv_hist(rgb: np.ndarray) -> np.ndarray:
    import cv2
    import numpy as np

    arr = np.asarray(rgb)
    if arr.ndim == 2:
        bgr = cv2.cvtColor(arr.astype(np.uint8), cv2.COLOR_GRAY2BGR)
    elif arr.ndim == 3 and arr.shape[2] == 4:
        bgr = cv2.cvtColor(arr[:, :, :3].astype(np.uint8), cv2.COLOR_RGB2BGR)
    elif arr.ndim == 3 and arr.shape[2] == 3:
        bgr = cv2.cvtColor(arr.astype(np.uint8), cv2.COLOR_RGB2BGR)
    else:
        bgr = np.asarray(arr, dtype=np.uint8)
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, np.array([0, 30, 30], dtype=np.uint8), np.array([179, 255, 255], dtype=np.uint8))
    if cv2.countNonZero(mask) < 8:
        mask = None
    hist = cv2.calcHist([hsv], [0, 1], mask, [16, 8], [0, 180, 0, 256])
    total = float(hist.sum())
    if total <= 0:
        return hist
    return hist / total


def _correlation(gray_a: np.ndarray, gray_b: np.ndarray) -> float:
    import cv2
    import numpy as np

    a = gray_a.astype(np.float32)
    b = gray_b.astype(np.float32)
    value = 0.0
    try:
        res = cv2.matchTemplate(a, b, cv2.TM_CCOEFF_NORMED)
        value = float(res[0, 0])
    except cv2.error:
        value = 0.0
    if not np.isfinite(value):
        value = 0.0
    return float(min(1.0, max(0.0, value)))


def icon_similarity(a_rgb: np.ndarray, b_rgb: np.ndarray, size: int = 32) -> float:
    import numpy as np

    if a_rgb is None or b_rgb is None:
        return 0.0
    try:
        a = np.asarray(a_rgb)
        b = np.asarray(b_rgb)
        if a.size == 0 or b.size == 0:
            return 0.0
        ga = _to_gray_resized(a, size)
        gb = _to_gray_resized(b, size)
        corr = _correlation(ga, gb)
        ha = _hsv_hist(a)
        hb = _hsv_hist(b)
        intersection = float(np.minimum(ha, hb).sum())
        intersection = float(min(1.0, max(0.0, intersection)))
        score = 0.5 * corr + 0.5 * intersection
        return float(min(1.0, max(0.0, score)))
    except Exception:
        return 0.0


def load_icon_rgb(path: Path) -> np.ndarray | None:
    import numpy as np

    try:
        with Image.open(Path(path)) as img:
            return np.array(img.convert("RGB"))
    except Exception:
        return None


def identify_title(
    title_image: Image.Image,
    dictionary,
    icons_dir: Path | None = None,
    icon_crop_rgb: np.ndarray | None = None,
    fuzzy_threshold: float = 0.82,
    icon_threshold: float = 0.55,
    ocr_fn=ocr_text,
) -> str | None:
    try:
        text = ocr_fn(title_image)
    except Exception:
        return None
    if not text:
        return None
    cands = dictionary.lookup(text, fuzzy_threshold)
    if not cands:
        return None
    cands = sorted(cands, key=lambda pair: pair[1], reverse=True)
    if len(cands) == 1:
        return cands[0][0]
    top_id, top_score = cands[0]
    second_score = cands[1][1]
    if top_score == 1.0 or (top_score - second_score) >= 0.05:
        return top_id

    if icon_crop_rgb is not None and icons_dir is not None:
        best_id = None
        best_score = -1.0
        for item_id, _ in cands:
            icon = load_icon_rgb(Path(icons_dir) / f"{item_id}.webp")
            if icon is None:
                continue
            score = icon_similarity(icon_crop_rgb, icon)
            if score > best_score:
                best_score = score
                best_id = item_id
        if best_id is not None and best_score >= icon_threshold:
            return best_id
        return None

    return top_id
