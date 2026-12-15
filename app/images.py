"""Free AI image generation via Pollinations URL API."""
from __future__ import annotations

import io
import urllib.parse

import requests

STYLES = {
    "realistic": ("واقعي", "photorealistic, ultra detailed"),
    "anime": ("أنمي", "anime style, vibrant"),
    "3d": ("ثلاثي الأبعاد", "3d render, pixar style, octane render"),
    "logo": ("شعار بسيط", "minimal flat logo, vector, clean background"),
    "icon": ("أيقونة", "flat app icon, centered, simple"),
}
SIZES = {"square": (1024, 1024), "portrait": (832, 1216), "landscape": (1216, 832)}


def build_prompt_url(base: str, prompt: str, style: str, size: str, seed: int = 0) -> str:
    style_text = STYLES.get(style, ("", ""))[1]
    full = f"{prompt}, {style_text}" if style_text else prompt
    w, h = SIZES.get(size, SIZES["square"])
    encoded = urllib.parse.quote(full, safe="")
    return f"{base.rstrip('/')}/{encoded}?width={w}&height={h}&seed={seed}&nologo=true"


def fetch_image(url: str, timeout: int = 120) -> bytes:
    resp = requests.get(url, timeout=timeout, headers={"User-Agent": "image-logo-bot/1.0"})
    resp.raise_for_status()
    ctype = resp.headers.get("Content-Type", "")
    if "image" not in ctype and len(resp.content) < 5000:
        raise RuntimeError(f"unexpected response: {ctype}")
    return resp.content


def as_file(data: bytes, name: str = "image.jpg") -> io.BytesIO:
    bio = io.BytesIO(data)
    bio.name = name
    return bio
