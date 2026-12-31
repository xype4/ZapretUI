"""Иконка приложения: общий файл assets/icon.png/.ico для окна, трея и меню."""

import os

from PIL import Image, ImageColor, ImageDraw, ImageFont

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ICON_PNG = os.path.join(BASE_DIR, "assets", "icon.png")
ICON_ICO = os.path.join(BASE_DIR, "assets", "icon.ico")


def _fallback_icon(size=64):
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle(
        [2, 2, size - 3, size - 3],
        radius=max(4, size // 4),
        fill=(31, 106, 165, 255),
    )
    try:
        font = ImageFont.truetype(
            r"C:\Windows\Fonts\segoeuib.ttf", max(8, int(size * 0.65))
        )
    except OSError:
        font = ImageFont.load_default()
    left, top, right, bottom = draw.textbbox((0, 0), "Z", font=font)
    x = (size - (right - left)) / 2 - left
    y = (size - (bottom - top)) / 2 - top
    draw.text((x, y), "Z", font=font, fill=(255, 255, 255, 255))
    return image


def load_icon_image(size=None):
    """Возвращает PIL-изображение иконки (при необходимости уменьшенное до size)."""
    try:
        image = Image.open(ICON_PNG).convert("RGBA")
    except Exception:
        image = _fallback_icon()
    if size:
        image = image.resize((int(size), int(size)), Image.Resampling.LANCZOS)
    return image


def make_info_symbol_image(width=44, height=38, color="#8a8a8a", font_size=30):
    """Перевёрнутый «!» (¡), точно отцентрированный по чернилам в области кнопки."""
    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    try:
        font = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", font_size)
    except OSError:
        font = ImageFont.load_default()
    left, top, right, bottom = draw.textbbox((0, 0), "¡", font=font)
    tw, th = right - left, bottom - top
    x = (width - tw) / 2.0 - left
    y = (height - th) / 2.0 - top
    draw.text(
        (x, y), "¡", font=font,
        fill=ImageColor.getrgb(color) + (255,),
    )
    return image
