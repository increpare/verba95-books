CREATE TABLE sources(id TEXT PRIMARY KEY, name TEXT, license TEXT, attribution TEXT, description TEXT, category TEXT, language TEXT, lookup_orthography TEXT, collection_id TEXT, collection_name TEXT, collection_order INTEGER, default_enabled INTEGER);
CREATE TABLE entries(id INTEGER PRIMARY KEY, stable_id TEXT UNIQUE, title TEXT, key TEXT, summary TEXT, pos TEXT, kind TEXT, language TEXT, sources TEXT, note TEXT, grammar TEXT, principal_parts TEXT, quantity_evidence TEXT, preview TEXT, book_headings TEXT);
CREATE TABLE headings(key TEXT, entry_id INTEGER, mode TEXT, PRIMARY KEY(key,entry_id,mode)) WITHOUT ROWID;
CREATE TABLE identities(identity TEXT PRIMARY KEY, entry_id INTEGER) WITHOUT ROWID;
CREATE TABLE "forms"(key TEXT,entry_id INTEGER,analysis,PRIMARY KEY(key,entry_id,analysis)) WITHOUT ROWID;
CREATE TABLE form_analyses(id INTEGER PRIMARY KEY,text TEXT NOT NULL UNIQUE);
CREATE TABLE sections(entry_id INTEGER, source_id TEXT, format TEXT, body BLOB);
CREATE TABLE inline_previews(entry_id INTEGER NOT NULL,key TEXT NOT NULL,source_id TEXT NOT NULL,preview TEXT NOT NULL,
    PRIMARY KEY(entry_id,key,source_id)) WITHOUT ROWID;
CREATE TABLE ranking_usage(entry_id INTEGER PRIMARY KEY,usage TEXT);
CREATE TABLE search_documents(rowid INTEGER PRIMARY KEY,entry_id INTEGER NOT NULL,source_id TEXT NOT NULL,body BLOB NOT NULL);
CREATE TABLE dictionary_content_blocks(id INTEGER PRIMARY KEY,codec TEXT NOT NULL,raw_size INTEGER NOT NULL,data BLOB NOT NULL);
CREATE VIRTUAL TABLE search USING fts5(title, text, content='', tokenize="unicode61 remove_diacritics 2 categories 'L* N* M*'");
