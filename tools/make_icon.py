from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"


def build_icon() -> Image.Image:
    size = 256
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((8, 8, size - 8, size - 8), radius=48, fill=(18, 20, 28, 255))
    draw.ellipse((40, 40, size - 40, size - 40), fill=(232, 216, 168, 255), outline=(160, 130, 70, 255), width=6)
    font = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 112)
    text = "≈"
    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    draw.text(((size - tw) / 2 - bbox[0], (size - th) / 2 - bbox[1]), text, font=font, fill=(40, 32, 12, 255))
    return image


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    image = build_icon()
    image.save(ASSETS / "app.png")
    image.save(ASSETS / "app.ico", format="ICO", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("saved:", ASSETS / "app.png", ASSETS / "app.ico")


if __name__ == "__main__":
    main()
