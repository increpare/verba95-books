# SPDX-License-Identifier: AGPL-3.0-only
# Copyright 2026 Stephen Lavelle. Prepared for the standalone edition 2026-12-20.
"""Turn staged SQLite books into independent, immutable DPK1 downloads."""
from compression import zstd
from ctypes import CDLL, POINTER, byref, c_int, c_size_t, c_void_p, create_string_buffer
from ctypes.util import find_library
from hashlib import file_digest
from itertools import groupby
import json
import os
from pathlib import Path
import shutil
import sqlite3
import struct
import sys
from tempfile import TemporaryDirectory
import zlib

PAGE = 4096
ZSTD_FLAG = 1 << 31


def library(name):
    for directory in ('/opt/homebrew/lib', '/usr/local/lib'):
        path = Path(directory) / f'lib{name}.dylib'
        if path.exists():
            return CDLL(str(path))
    path = find_library(name)
    if not path:
        raise RuntimeError(f'Missing {name}. Install brotli and lz4 before building books.')
    return CDLL(path)


lz4 = library('lz4').LZ4_compress_HC
lz4.argtypes = [c_void_p, c_void_p, c_int, c_int, c_int]
brotli = library('brotlienc').BrotliEncoderCompress
brotli.argtypes = [c_int, c_int, c_int, c_size_t, c_void_p, POINTER(c_size_t), c_void_p]


def varint(n):
    value = bytearray()
    while n >= 128:
        value.append(128 | (n & 127))
        n >>= 7
    value.append(n)
    return value


def form_block(rows):
    # Streams restart at every block. Prefix lengths count UTF-8 bytes.
    keys, counts, links, labels = bytearray(), bytearray(), bytearray(), bytearray()
    previous, last_id = b'', 0
    for key, pairs in rows:
        common = 0
        while common < min(len(key), len(previous)) and key[common] == previous[common]:
            common += 1
        keys.extend(varint(len(previous) - common))
        keys.extend(key[common:] + b'\0')
        previous = key
        counts.extend(varint(len(pairs)))
        for entry_id, label in pairs:
            delta = entry_id - last_id
            last_id = entry_id
            links.extend(varint(2 * delta if delta >= 0 else -2 * delta - 1))
            labels.extend(label + b'\0')
    raw = struct.pack('<III', len(keys), len(counts), len(links)) + keys + counts + links + labels
    if len(raw) > 64 * 1024 * 1024:
        raise ValueError('Form group exceeds reader limit')
    buffer = create_string_buffer(2 * len(raw) + 1024)
    size = c_size_t(len(buffer))
    if not brotli(6, 22, 0, len(raw), raw, byref(size), buffer):
        raise ValueError('Could not encode form block')
    return len(raw), buffer.raw[:size.value]


def pack_forms(db):
    if not db.execute('SELECT 1 FROM forms LIMIT 1').fetchone():
        return
    db.execute('CREATE TABLE form_keys(first_key TEXT PRIMARY KEY,body BLOB) WITHOUT ROWID')

    def emit(rows):
        size, packed = form_block(rows)
        block = db.execute("INSERT INTO dictionary_content_blocks(codec,raw_size,data) VALUES ('br',?,?)",
                           (size, packed)).lastrowid
        ref = struct.pack('<4sIII', b'DCB1', block, 0, size)
        db.execute('INSERT INTO form_keys VALUES(?,?)', (rows[0][0].decode(), ref))

    rows, size = [], 0
    forms = db.execute("""SELECT f.key,f.entry_id,coalesce(a.text,f.analysis)
        FROM forms f LEFT JOIN form_analyses a ON typeof(f.analysis)='integer' AND a.id=f.analysis
        ORDER BY f.key,f.entry_id,f.analysis""")
    for key, group in groupby(forms, lambda row: row[0]):
        pairs = [(entry_id, label.encode()) for _, entry_id, label in group]
        if '\0' in key or any(b'\0' in label for _, label in pairs):
            raise ValueError('Embedded NUL in form data')
        rows.append((key.encode(), pairs))
        size += len(key.encode()) + sum(len(label) + 7 for _, label in pairs)
        if size >= 60_000:
            emit(rows)
            rows, size = [], 0
    if rows:
        emit(rows)
    db.execute('DROP TABLE forms')
    db.execute('DROP TABLE form_analyses')


def pack_content(db):
    # A book never needs a dictionary from another download.
    db.execute('CREATE TABLE book_dictionary(data BLOB)')
    count, = db.execute('SELECT count(*) FROM dictionary_content_blocks').fetchone()
    dictionary = None
    if count >= 100:
        samples = []
        for packed, in db.execute('SELECT data FROM dictionary_content_blocks WHERE id % ? = 0 ORDER BY id LIMIT 900',
                                  (max(1, count // 900),)):
            raw = zlib.decompress(packed)
            samples.extend(raw[i:i + 4096] for i in range(0, min(65536, len(raw)), 8192))
        if len(samples) > 300:
            dictionary = zstd.train_dict(samples, 65536)
            db.execute('INSERT INTO book_dictionary VALUES(?)', (dictionary.dict_content,))
    for block, data in db.execute('SELECT id,data FROM dictionary_content_blocks ORDER BY id'):
        packed = zstd.compress(zlib.decompress(data), level=17,
                               zstd_dict=dictionary.as_digested_dict if dictionary else None)
        if len(packed) < len(data):
            db.execute("UPDATE dictionary_content_blocks SET codec='zstd',data=? WHERE id=?", (packed, block))


def compact_metadata(db):
    # Generated constants preserve SELECT * and multi-volume books with varying fields.
    for table, columns in [('entries', ['sources', 'kind', 'language', 'pos', 'grammar',
                                        'quantity_evidence', 'principal_parts', 'note', 'preview']),
                           ('sections', ['source_id', 'format']), ('search_documents', ['source_id'])]:
        schema, = db.execute('SELECT sql FROM sqlite_master WHERE name=?', (table,)).fetchone()
        keep = [row[1] for row in db.execute(f'PRAGMA table_info({table})')]
        for col in columns:
            values = db.execute(f'SELECT DISTINCT quote({col}) FROM {table} LIMIT 2').fetchall()
            if len(values) != 1:
                continue
            field = f'{col} TEXT'
            if field + ' NOT NULL' in schema:
                field += ' NOT NULL'
            if field not in schema:
                raise ValueError(f'Unexpected schema for {table}.{col}')
            schema = schema.replace(field, f'{field} AS ({values[0][0]}) VIRTUAL', 1)
            keep.remove(col)
        db.execute(f'ALTER TABLE {table} RENAME TO old_rows')
        db.execute(schema)
        db.execute(f'INSERT INTO {table} SELECT {",".join(keep)} FROM old_rows ORDER BY rowid')
        db.execute('DROP TABLE old_rows')
    db.execute('CREATE INDEX section_entry ON sections(entry_id)')
    # Library.entries resolves both stable IDs and aliases.
    db.execute('DELETE FROM identities WHERE identity=(SELECT stable_id FROM entries WHERE id=entry_id)')


def write_pages(source, dest, dense):
    count, remainder = divmod(source.stat().st_size, PAGE)
    if remainder or not count:
        raise ValueError('Invalid SQLite page count')
    offsets = []
    buffer = create_string_buffer(PAGE)
    with source.open('rb') as src, dest.open('wb') as out:
        out.seek(16 + 4 * (count + 1))
        for page in range(1, count + 1):
            raw = src.read(PAGE)
            length = lz4(raw, buffer, PAGE, PAGE - 1, 10)
            data = buffer.raw[:length] if length else raw
            offset = out.tell()
            if page in dense:
                packed = zstd.compress(raw, level=10)
                if len(packed) < len(data):
                    data = packed
                    offset |= ZSTD_FLAG
            offsets.append(offset)
            out.write(data)
        if out.tell() >= ZSTD_FLAG:
            raise ValueError('Compressed book exceeds DPK1 offset limit')
        offsets.append(out.tell())
        out.seek(0)
        out.write(struct.pack('<4sIII', b'DPK1', PAGE, count, 2))
        out.write(struct.pack(f'<{len(offsets)}I', *offsets))


def compress_book(args):
    source, output, book = args
    with TemporaryDirectory(dir=output) as temp:
        path = Path(temp) / 'book.sqlite'
        shutil.copyfile(source / (book['digest'] + '.sqlite'), path)
        db = sqlite3.connect(path, isolation_level=None)
        try:
            db.executescript('PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF; PRAGMA temp_store=MEMORY; BEGIN')
            compact_metadata(db)
            pack_content(db)
            pack_forms(db)
            db.execute('PRAGMA user_version=10')
            db.execute('COMMIT')
            db.executescript('PRAGMA page_size=4096; VACUUM; ANALYZE')
            dense = {p for p, in db.execute("""SELECT pageno FROM dbstat
                WHERE name IN ('search_data','sections','section_entry')""")}
        finally:
            db.close()
        dest = Path(temp) / 'packed'
        write_pages(path, dest, dense)
        with dest.open('rb') as stream:
            digest = file_digest(stream, 'sha256').hexdigest()
        size = dest.stat().st_size
        dest.replace(output / (digest + '.sqlite'))
        return {**book, 'digest': digest, 'bytes': size}


