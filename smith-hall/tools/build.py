#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
# Copyright 2026 Stephen Lavelle. Prepared for the standalone edition 2026-12-20.
"""Build the edited Smith–Hall dictionary without the Verba95 application."""
import argparse
from pathlib import Path
import json
import sqlite3
import struct
import zlib
from reader_markup import lookup_key

ROOT = Path(__file__).resolve().parents[1]
SOURCE = 'smith-hall-1871-dp'


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(',', ':'))


class Blocks:
    """Reference individual slices of compressed UTF-8 data with DCB1 records."""
    def __init__(self, db, limit):
        self.db = db
        self.limit = limit
        self.raw = bytearray()

    def put(self, text):
        data = text.encode('utf-8')
        if self.raw and len(data) + len(self.raw) > self.limit:
            self.flush()
        if not self.raw:
            self.block = self.db.execute(
                "INSERT INTO dictionary_content_blocks(codec,raw_size,data) VALUES ('zlib',0,X'')"
            ).lastrowid
        ref = struct.pack('<4sIII', b'DCB1', self.block, len(self.raw), len(data))
        self.raw.extend(data)
        return ref

    def flush(self):
        if self.raw:
            self.db.execute('UPDATE dictionary_content_blocks SET raw_size=?, data=? WHERE id=?',
                            (len(self.raw), zlib.compress(self.raw, 9), self.block))
            self.raw.clear()


def read_records():
    for path in sorted((ROOT / 'entries').glob('*.jsonl')):
        with path.open(encoding='utf-8') as stream:
            for line in stream:
                yield json.loads(line)


def build(out):
    index = json.loads((ROOT / 'index.json').read_text(encoding='utf-8'))
    titles = {r['id']: r for r in index['entries']}
    with sqlite3.connect(out / 'book.sqlite') as db, sqlite3.connect(out / 'desktop.sqlite') as desktop:
        db.executescript((ROOT / 'tools/schema.sql').read_text(encoding='utf-8'))
        desktop.executescript("""
            CREATE TABLE articles (rowid INTEGER PRIMARY KEY, source_id TEXT NOT NULL,
                record_id TEXT NOT NULL, headword TEXT NOT NULL, headword_key TEXT NOT NULL,
                text TEXT NOT NULL, locator TEXT NOT NULL, quality TEXT NOT NULL, UNIQUE(source_id,record_id));
            CREATE TABLE article_structures (article_rowid INTEGER PRIMARY KEY, document TEXT NOT NULL);
            CREATE TABLE article_latin_tokens (article_rowid INTEGER PRIMARY KEY, document TEXT NOT NULL);
            CREATE INDEX article_key ON articles(headword_key);
        """)
        for table in ('sources', 'headings', 'identities', 'ranking_usage'):
            columns = [r[1] for r in db.execute(f'PRAGMA table_info({table})')]
            names = ','.join(':' + col for col in columns)
            db.executemany(f'INSERT INTO {table} VALUES ({names})', index[table])
        sections, search = Blocks(db, 65536), Blocks(db, 16384)
        for record in read_records():
            row, entry = record['row'], record['entry']
            title = titles.pop(entry)
            head, text = record['headword'], record['text']
            desktop.execute('INSERT INTO articles VALUES (?,?,?,?,?,?,?,?)',
                            (row, SOURCE, record['id'], head, lookup_key(head), text,
                             encode(record['sourceLocator']), encode({'status': 'transcribed-unverified',
                                                                      'quantityAuthority': False})))
            for field, table in [('structuredContent', 'article_structures'), ('latinTokens', 'article_latin_tokens')]:
                if field in record:
                    desktop.execute(f'INSERT INTO {table} VALUES (?,?)', (row, encode(record[field])))
            db.execute('INSERT INTO entries VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                       (entry, title['stable_id'], title['title'], title['key'], ' '.join(text.split())[:140],
                        '', 'entries', 'english', encode([SOURCE]), '', '', '', '', '', None))
            body = dict(id=f'row:{row}', title=record.get('title', head), sourceId=SOURCE, text=text)
            for key in ('note', 'structuredContent', 'sourceEdition', 'latinTokens'):
                if key in record:
                    body[key] = record[key]
            db.execute('INSERT INTO sections VALUES (?,?,?,?)', (entry, SOURCE, 'text', sections.put(encode(body))))
            doc = db.execute('INSERT INTO search_documents(entry_id,source_id,body) VALUES (?,?,?)',
                             (entry, SOURCE, search.put(text))).lastrowid
            db.execute('INSERT INTO search(rowid,title,text) VALUES (?,?,?)', (doc, title['key'], lookup_key(text)))
        if titles:
            raise ValueError(f'{len(titles)} missing records')
        sections.flush()
        search.flush()
        db.executescript("""
            CREATE INDEX section_entry ON sections(entry_id);
            PRAGMA user_version=7;
            INSERT INTO search(search) VALUES('optimize');
            ANALYZE;
            VACUUM;
        """)
        if not db.execute("SELECT 1 FROM search WHERE search MATCH 'littera' LIMIT 1").fetchone():
            raise ValueError('FTS check failed')
    db.close()
    desktop.close()
    print(f"Built {len(index['entries']):,} entries in {out}")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, nargs='?', default=ROOT / 'build')
    parser.add_argument('--pack', action='store_true', help='also produce the compressed DPK1 book')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    if any((args.output / file).exists() for file in ('book.sqlite', 'desktop.sqlite')):
        parser.error('Choose an output directory without previous SQLite files.')
    build(args.output)
    if args.pack:
        from compress import compress_book
        print(encode(compress_book((args.output, args.output, {'digest': 'book'}))))

