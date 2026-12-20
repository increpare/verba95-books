#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
# Copyright 2026 Stephen Lavelle. Prepared for the standalone edition 2026-12-20.
"""Render the editable Smith–Hall records as linked Markdown reading pages."""
from pathlib import Path
import html
import json
import re

ROOT = Path(__file__).resolve().parents[1]


def escape(value):
    text = html.escape(value, quote=False)
    return re.sub(r'([\\*_\[\]~`|$#])', r'\\\1', text).replace('@', '&#64;')


def short(heading):
    heading = ' '.join(heading.split())
    return escape(heading[:53] + '…' if len(heading) > 54 else heading)


def format_text(record):
    # The transcription marks spans in UTF-16, even for non-BMP characters.
    raw = record['text'].encode('utf-16-le')
    tags = {'bold': 'strong', 'emphasis': 'em'}
    left = 0
    pieces = []
    for span in sorted(record.get('structuredContent', {}).get('inline', []), key=lambda s: s['start']):
        tag = tags.get(span['kind'])
        start, end = 2 * span['start'], 2 * span['end']
        if not tag or start < left or end > len(raw):
            continue
        pieces.append(escape(raw[left:start].decode('utf-16-le')))
        pieces.append(f"<{tag}>" + escape(raw[start:end].decode('utf-16-le')) + f"</{tag}>")
        left = end
    pieces.append(escape(raw[left:].decode('utf-16-le')))
    text = ''.join(pieces)
    return re.sub(r'(?<!\n)\n(?!\n)', ' ', text)


def render():
    pages = ROOT / 'read'
    pages.mkdir(exist_ok=True)
    parts = sorted((ROOT / 'entries').glob('*.jsonl'))
    links = []
    total = 0
    for i, part in enumerate(parts):
        records = [json.loads(line) for line in part.read_text(encoding='utf-8').split('\n') if line]
        start, end = short(records[0]['headword']), short(records[-1]['headword'])
        target = pages / (part.stem + '.md')
        links.append(f'| [{start} – {end}](read/{target.name}) | {len(records):,} | [JSONL](entries/{part.name}) |')
        total += len(records)
        nav = []
        if i:
            nav.append(f'[← Previous]({parts[i-1].stem}.md)')
        nav.extend(['[Contents](../contents.md)', f'[Entry data](../entries/{part.name})'])
        if i + 1 < len(parts):
            nav.append(f'[Next →]({parts[i+1].stem}.md)')
        bar = ' · '.join(nav)
        title = f'# Smith–Hall · {start} – {end}'
        credit = ('William Smith and Theophilus D. Hall · Distributed Proofreaders and Nitin Prasad (Morcus)  \n'
                  'Adapted by Stephen Lavelle, 20 December 2026 · [Changes and source](../README.md) · '
                  '[GNU AGPLv3](../LICENSE) · No warranty')
        entries = [f"### {escape(r['headword'])}\n\n{format_text(r)}" for r in records]
        target.write_text('\n\n'.join([title, bar, credit, *entries, '---', bar]) + '\n', encoding='utf-8')
    (ROOT / 'contents.md').write_text(f"""# Smith–Hall English–Latin Dictionary

[Library](../README.md) · [Read from the beginning](read/{parts[0].stem}.md) · [Source and changes](README.md) · [AGPLv3](LICENSE)

{total:,} entries in transcription order. Each link opens a section of the book. Follow **Entry data** for its complete text, source readings, formatting and lexical annotations.

| Read by headword | Entries | Data |
| --- | ---: | --- |
""" + '\n'.join(links) + '\n', encoding='utf-8')


if __name__ == '__main__':
    render()

