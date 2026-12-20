# Smith–Hall • Verba95 1.0

[Browse by headword](contents.md) · [Start reading](read/0001.md) · [Library](../README.md)

**Quantity** 100% · **Quality** Med

The Distributed Proofreaders transcription covers the dictionary and the proper-name supplement. The import was checked throughout for article boundaries and markup. Selected readings were compared with page images.

**Editable source for all 37,273 entries** of William Smith and Theophilus D. Hall’s *A Copious and Critical English–Latin Dictionary* (1871), as read in the Verba95 apps.

The historical edition is in the public domain. The [Distributed Proofreaders transcription published by Nitin Prasad (Morcus)](https://github.com/nkprasad12/smithandhall/tree/9582f793bf424d8b2ee2cbca1289b7934a19a05c), this modified transcription and the conversion tools here are distributed under the [GNU Affero General Public License, version 3](LICENSE). You may copy, modify and redistribute the covered material under that licence. There is no warranty, including for accuracy, merchantability or fitness for a particular purpose. See the licence for details.

## Changes by Stephen Lavelle • 20 December 2026

Verba95 recovers article boundaries, expands repeated headings, interprets the transcription’s quantity marks, corrects readings and adds searchable aliases, identifiers, formatting and lexical annotations. Some suggested vowel lengths are inferred. Check the original readings before relying on them. The 2026 conversion scripts in this directory are © Stephen Lavelle and licensed under AGPL-3.0-only.

## Edit the book

* [entries](entries) contains the edited source. Each UTF-8 line is a complete JSON object. Files are in reading order. Edit `text` for the displayed reading. Keep `sourceEdition` for the diplomatic reading, and update any affected `structuredContent` and `latinTokens` spans in UTF-16 code units. Use `sourceLocator` to find the original passage.
* [index.json](index.json) contains the editable headings, aliases and identifiers for search. Keep the matching numeric `entry` and `row` values stable. If you change a headword, update its title and keys here too.
* [upstream](upstream) preserves the unmodified source file. To inspect the first import before the editorial changes, run `python3 tools/import_dp.py > original.jsonl`. Run `python3 tools/import_dp.py --self-test` to check the importer. Importing again does not recreate subsequent editorial choices.
* [web/smith-hall.jsonl.gz](web/smith-hall.jsonl.gz) is the older editable download from the Verba web credits page. Use `gzip -dc web/smith-hall.jsonl.gz` to read it. Use [entries](entries) for the apps.

Run `python3 tools/reading.py` after editing to refresh the contents and reading pages.

## Rebuild

Run from this directory with Python 3.10+ and SQLite with FTS5. Use a fresh output directory for each build.

```sh
python3 tools/build.py build
sqlite3 build/desktop.sqlite "SELECT headword, text FROM articles WHERE headword_key='light';"
```

This produces a plain SQLite desktop article database and a searchable `book.sqlite` with compressed section blocks and the mobile search index. No network connection, private files or Verba95 installation is needed. You can read the entire text from `articles` or export it with standard SQLite tools.

For the mobile DPK1 container, use Python 3.14+ with `compression.zstd`, SQLite with FTS5 and dbstat, and the LZ4 and Brotli shared libraries (e.g. `brew install lz4 brotli`).

```sh
python3 tools/build.py --pack packed
```

The digest in the output names the compressed file in `packed/`. The standalone build preserves the book’s readings and annotations. It omits combined previews from other dictionaries and generates fresh summaries and indexes. Database layouts, compression and checksums can differ from a multi-book release. The reader application is distributed separately.

