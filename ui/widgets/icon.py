"""Иконка приложения: общий файл assets/icon.png/.ico для окна, трея и меню."""

import os

from PIL import Image, ImageColor, ImageDraw, ImageFont

from ui import theme

BASE_DIR = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)
ICON_PNG = os.path.join(BASE_DIR, "assets", "icon.png")
ICON_ICO = os.path.join(BASE_DIR, "assets", "icon.ico")


def _rgba(color):
    return ImageColor.getrgb(color) + (255,)


def _fallback_icon(size=64):
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle(
        [2, 2, size - 3, size - 3],
        radius=max(4, size // 4),
        fill=_rgba(theme.COLOR_PRIMARY),
    )
    try:
        font = ImageFont.truetype(
            theme.FONT_FILE_BOLD, max(8, int(size * 0.65))
        )
    except OSError:
        font = ImageFont.load_default()
    left, top, right, bottom = draw.textbbox((0, 0), "Z", font=font)
    x = (size - (right - left)) / 2 - left
    y = (size - (bottom - top)) / 2 - top
    draw.text(
        (x, y), "Z", font=font, fill=_rgba(theme.COLOR_WHITE)
    )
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


def make_info_symbol_image(
    width=theme.INFO_IMAGE_SIZE[0],
    height=theme.INFO_IMAGE_SIZE[1],
    color=theme.COLOR_TAB_ICON_INACTIVE,
    font_size=theme.INFO_IMAGE_FONT_SIZE,
):
    """Перевёрнутый «!» (¡), точно отцентрированный по чернилам в области кнопки."""
    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    try:
        font = ImageFont.truetype(theme.FONT_FILE_BOLD, font_size)
    except OSError:
        font = ImageFont.load_default()
    symbol = theme.ICON_INFO_SYMBOL
    left, top, right, bottom = draw.textbbox((0, 0), symbol, font=font)
    tw, th = right - left, bottom - top
    x = (width - tw) / 2.0 - left
    y = (height - th) / 2.0 - top
    draw.text((x, y), symbol, font=font, fill=_rgba(color))
    return image
