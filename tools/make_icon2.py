from __future__ import annotations

from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
SOURCE = ROOT / "Logo.png"
ICON_SIZES = ((16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256))
TRAY_PNG_SIZE = 64
LOGO_PNG_SIZE = 128


def _source() -> Image.Image:
    if not SOURCE.exists():
        raise FileNotFoundError(f"нет исходника логотипа: {SOURCE}")
    return Image.open(SOURCE).convert("RGBA")


def build_icon(output: Path) -> Path:
    image = _source()
    frames = [image.resize(size, Image.LANCZOS) for size in ICON_SIZES]
    frames[-1].save(
        output,
        format="ICO",
        sizes=list(ICON_SIZES),
        append_images=frames[:-1],
    )
    return output


def build_png(output: Path, size: int) -> Path:
    image = _source().resize((size, size), Image.LANCZOS)
    image.save(output, format="PNG", optimize=True)
    return output


if __name__ == "__main__":
    icon = build_icon(ASSETS / "app.ico")
    tray = build_png(ASSETS / "app.png", TRAY_PNG_SIZE)
    logo = build_png(ASSETS / "logo.png", LOGO_PNG_SIZE)
    print("icon:", icon, "tray:", tray, "logo:", logo)
