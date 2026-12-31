"""Иконка приложения: общий файл assets/icon.png/.ico и статусные иконки трея."""

import os

from PIL import Image, ImageColor, ImageDraw, ImageFont

from ui import theme

BASE_DIR = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)
ICON_PNG = os.path.join(BASE_DIR, "assets", "icon.png")
ICON_ICO = os.path.join(BASE_DIR, "assets", "icon.ico")


def _rgba(color, alpha=255):
    return ImageColor.getrgb(color) + (alpha,)


def _mix(c1, c2, t):
    return tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))


def _draw_icon(render_size, dot_color=None):
    """Рисует иконку в высоком разрешении: синий скруглённый квадрат, белая Z, точка."""
    S = render_size
    image = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    top = ImageColor.getrgb(theme.COLOR_ICON_TOP)
    bottom = ImageColor.getrgb(theme.COLOR_ICON_BOTTOM)

    gradient = Image.new("RGBA", (S, S))
    gd = ImageDraw.Draw(gradient)
    for y in range(S):
        c = _mix(top, bottom, y / max(1, S - 1))
        gd.line([(0, y), (S, y)], fill=c + (255,))

    pad = int(S * 0.035)
    radius = int(S * 0.22)
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        [pad, pad, S - pad - 1, S - pad - 1], radius=radius, fill=255
    )
    image.paste(gradient, (0, 0), mask)
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle(
        [pad, pad, S - pad - 1, S - pad - 1],
        radius=radius,
        outline=_rgba(theme.COLOR_WHITE, 60),
        width=max(1, int(S * 0.012)),
    )

    # Белая буква Z, отцентрированная по чернилам
    try:
        font = ImageFont.truetype(theme.FONT_FILE_BOLD, int(S * 0.66))
    except OSError:
        font = ImageFont.load_default()
    left, top_b, right, bottom_b = draw.textbbox((0, 0), "Z", font=font)
    tw, th = right - left, bottom_b - top_b
    tx = (S - tw) / 2.0 - left
    ty = (S - th) / 2.0 - top_b - S * 0.01
    draw.text((tx, ty), "Z", font=font, fill=_rgba(theme.COLOR_WHITE))

    if dot_color:
        cx = S * 0.79
        cy = S * 0.79
        r = S * 0.195
        draw.ellipse(
            [cx - r, cy - r, cx + r, cy + r],
            fill=_rgba(theme.COLOR_WHITE),
        )
        r2 = r * 0.76
        draw.ellipse(
            [cx - r2, cy - r2, cx + r2, cy + r2],
            fill=_rgba(dot_color),
        )
    return image


def _icon_at_size(size, dot_color=None):
    size = int(size)
    render_size = max(512, size * 4) if size < 512 else size * 2
    image = _draw_icon(render_size, dot_color)
    return image.resize((size, size), Image.Resampling.LANCZOS)


def render_app_icon(size=1024):
    """Основная иконка приложения без точки состояния."""
    return _icon_at_size(size, None)


def make_status_icon(running, size=theme.TRAY_ICON_SIZE):
    """Иконка трея/меню трея: зелёная точка — запущено, красная — остановлено."""
    color = theme.COLOR_SUCCESS if running else theme.COLOR_DANGER
    return _icon_at_size(size, color)


def load_icon_image(size=None):
    """Возвращает PIL-изображение иконки приложения (без точки состояния)."""
    try:
        image = Image.open(ICON_PNG).convert("RGBA")
    except Exception:
        image = render_app_icon(512)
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
