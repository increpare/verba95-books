# SPDX-License-Identifier: AGPL-3.0-only
# Copyright 2026 Stephen Lavelle. Prepared for the standalone edition 2026-12-20.
"""Project source markup onto normalized UTF-16 dictionary text."""
from __future__ import annotations

import re
import unicodedata


def utf16(text):
    return len(text.encode("utf-16-le")) // 2


def lookup_key(label, *, latin_uvij=False):
    folded = "".join(c for c in unicodedata.normalize("NFD", label) if not unicodedata.category(c).startswith("M"))
    folded = folded.lower().replace("ß", "ss").replace("æ", "ae").replace("œ", "oe")
    if latin_uvij:
        folded = folded.replace("j", "i").replace("v", "u")
    return " ".join(re.findall(r"[^\W_]+", folded))


def inline_offsets(raw, ranges, collapse):
    """Keep inline coordinates aligned with the importer's whitespace projection.

    Ranges contain Python string offsets. Trim the spans on the original text
    so a shared whitespace run belongs to the surrounding prose.
    """
    normalized = collapse(raw)
    leading = utf16(normalized[:len(normalized) - len(normalized.lstrip())])
    offsets = {}

    def offset(index):
        if index not in offsets:
            offsets[index] = utf16(collapse(raw[:index])) - leading
        return offsets[index]

    result = []
    for item in ranges:
        start, end = item["start"], item["end"]
        piece = raw[start:end]
        if not piece.strip():
            continue
        start += len(piece) - len(piece.lstrip())
        end -= len(piece) - len(piece.rstrip())
        result.append({**item, "start": offset(start), "end": offset(end)})
    return result


def shifted_inline(ranges, offset):
    return [{**item, "start": item["start"] + offset, "end": item["end"] + offset} for item in ranges]


def reading_block(text, start, end, kind="paragraph"):
    piece = text[start:end]
    start += len(piece) - len(piece.lstrip())
    piece = piece.strip()
    return {"type": kind, "text": piece, "start": utf16(text[:start]), "end": utf16(text[:start]) + utf16(piece)}


def paragraph_blocks(text):
    return [reading_block(text, m.start(), m.end())
            for m in re.finditer(r"\S.*?(?=\n[ \t]*\n|\Z)", text, re.S)]


def structure(blocks, inline):
    return {"coordinateSystem": "utf16", "blocks": blocks, "inline": inline}
