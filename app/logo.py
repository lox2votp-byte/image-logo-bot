"""Local logo generation with PIL: gradient, shape emblem, name + slogan.

Arabic text: uses an Arabic-capable font when available. PIL's libraqm (if
installed) shapes RTL correctly; otherwise text still renders with the font.
"""
from __future__ import annotations

import glob
import io
import math

from PIL import Image, ImageDraw, ImageFont

COLORS = {
    "green": ((16, 185, 129), (6, 95, 70)),
    "blue": ((59, 130, 246), (30, 58, 138)),
    "purple": ((168, 85, 247), (88, 28, 135)),
    "orange": ((249, 115, 22), (154, 52, 18)),
    "dark": ((55, 65, 81), (17, 24, 39)),
    "gold": ((245, 197, 66), (146, 64, 14)),
    "clear": ((0, 0, 0), (0, 0, 0)),
}

_FONT_PATTERNS = [
    "/usr/share/fonts/**/NotoKufiArabic-Bold.ttf",
    "/usr/share/fonts/**/NotoSansArabic-Bold.ttf",
    "/usr/share/fonts/**/NotoNaskhArabic-Bold.ttf",
    "/usr/share/fonts/**/DejaVuSans-Bold.ttf",
]


def _font(size: int) -> ImageFont.FreeTypeFont:
    for pattern in _FONT_PATTERNS:
        for path in glob.glob(pattern, recursive=True):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def _gradient(size: int, top: tuple, bottom: tuple) -> Image.Image:
    img = Image.new("RGB", (size, size))
    draw = ImageDraw.Draw(img)
    for y in range(size):
        ratio = y / size
        color = tuple(int(top[i] + (bottom[i] - top[i]) * ratio) for i in range(3))
        draw.line([(0, y), (size, y)], fill=color)
    return img


def _fit_font(draw: ImageDraw.ImageDraw, text: str, max_width: int, start: int):
    size = start
    while size > 18:
        font = _font(size)
        if draw.textlength(text, font=font) <= max_width:
            return font
        size -= 6
    return _font(18)


def make_logo(name: str, slogan: str = "", color: str = "green", size: int = 1024) -> bytes:
    clear = color == "clear"
    if clear:
        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    else:
        top, bottom = COLORS.get(color, COLORS["green"])
        img = _gradient(size, top, bottom).convert("RGBA")
    draw = ImageDraw.Draw(img, "RGBA")

    # emblem: ring + star/diamond
    cx, cy, r = size // 2, int(size * 0.34), int(size * 0.17)
    ink = (17, 24, 39, 255) if clear else (255, 255, 255, 235)
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=ink, width=max(6, size // 90))
    points = []
    for i in range(10):
        angle = -math.pi / 2 + i * math.pi / 5
        radius = r * 0.62 if i % 2 == 0 else r * 0.28
        points.append((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
    draw.polygon(points, fill=(17, 24, 39, 255) if clear else (255, 255, 255, 240))

    name = (name or "Logo").strip()[:40]
    font = _fit_font(draw, name, int(size * 0.86), int(size * 0.13))
    draw.text((size // 2, int(size * 0.60)), name, font=font,
              fill=(17, 24, 39, 255) if clear else "white", anchor="mm")

    if slogan and slogan.strip() != "-":
        slogan = slogan.strip()[:60]
        sfont = _fit_font(draw, slogan, int(size * 0.8), int(size * 0.055))
        draw.line([(size * 0.3, size * 0.70), (size * 0.7, size * 0.70)],
                  fill=(255, 255, 255, 160), width=max(3, size // 220))
        draw.text((size // 2, int(size * 0.76)), slogan, font=sfont,
                  fill=(255, 255, 255, 220), anchor="mm")

    out = io.BytesIO()
    img.save(out, format="PNG")
    return out.getvalue()
