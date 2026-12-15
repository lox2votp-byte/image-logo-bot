"""HTML escaping and UTF-16 offset helpers for Telegram MessageEntity."""
from __future__ import annotations

import html


def escape_html(text: str) -> str:
    return html.escape(text or "", quote=False)


def utf16_len(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


def utf16_offset_map(text: str) -> list[int]:
    """Map python char index -> UTF-16 code unit offset (Telegram measures UTF-16)."""
    offsets = [0]
    total = 0
    for ch in text:
        total += 2 if ord(ch) > 0xFFFF else 1
        offsets.append(total)
    return offsets


def entity_text(text: str, entity) -> str:
    """Extract entity substring using UTF-16 offset/length."""
    data = text.encode("utf-16-le")
    start = entity.offset * 2
    end = start + entity.length * 2
    return data[start:end].decode("utf-16-le", errors="ignore")
