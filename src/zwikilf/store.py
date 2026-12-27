# -*- coding: utf-8 -*-
"""SQLite persistence for zWiki-LF.

Tables
------
pages        one row per wiki page (current revision snapshot)
revisions    immutable history, one row per save (full snapshot)
submissions  external tool-flow submissions waiting for review
activity     human-readable activity log (web / cli / lingofuse / api)
"""

from __future__ import annotations

import os
import sqlite3
import threading
from typing import Any, Dict, List, Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS pages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    content TEXT NOT NULL DEFAULT '',
    summary TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT 'general',
    tags TEXT NOT NULL DEFAULT '',
    author TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT 'web',
    protected INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    current_rev INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS revisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    page_id INTEGER NOT NULL,
    slug TEXT NOT NULL,
    rev INTEGER NOT NULL,
    title TEXT NOT NULL,
    content TEXT NOT NULL DEFAULT '',
    summary TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT 'general',
    tags TEXT NOT NULL DEFAULT '',
    author TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT 'web',
    comment TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    UNIQUE(page_id, rev)
);
CREATE INDEX IF NOT EXISTS idx_revisions_slug ON revisions(slug, rev);
CREATE TABLE IF NOT EXISTS submissions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL DEFAULT 'page',
    source TEXT NOT NULL DEFAULT '',
    author TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL,
    target_slug TEXT NOT NULL DEFAULT '',
    content TEXT NOT NULL DEFAULT '',
    summary TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT 'general',
    tags TEXT NOT NULL DEFAULT '',
    url TEXT NOT NULL DEFAULT '',
    dedupe_key TEXT NOT NULL DEFAULT '',
    attach_mode TEXT NOT NULL DEFAULT 'auto',
    payload TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'pending',
    created_at TEXT NOT NULL,
    reviewed_at TEXT NOT NULL DEFAULT '',
    reviewer TEXT NOT NULL DEFAULT '',
    review_note TEXT NOT NULL DEFAULT '',
    result_slug TEXT NOT NULL DEFAULT '',
    result_rev INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_submissions_status ON submissions(status, id);
CREATE TABLE IF NOT EXISTS activity (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    kind TEXT NOT NULL,
    actor TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT '',
    slug TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL DEFAULT '',
    detail TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_activity_ts ON activity(id DESC);
CREATE TABLE IF NOT EXISTS doc_sources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    root TEXT NOT NULL DEFAULT '',
    path TEXT NOT NULL UNIQUE,
    filename TEXT NOT NULL DEFAULT '',
    ext TEXT NOT NULL DEFAULT '',
    size INTEGER NOT NULL DEFAULT 0,
    mtime INTEGER NOT NULL DEFAULT 0,
    sha256 TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending',
    converter TEXT NOT NULL DEFAULT '',
    error TEXT NOT NULL DEFAULT '',
    page_slug TEXT NOT NULL DEFAULT '',
    page_title TEXT NOT NULL DEFAULT '',
    page_rev INTEGER NOT NULL DEFAULT 0,
    job_id INTEGER NOT NULL DEFAULT 0,
    relative_path TEXT NOT NULL DEFAULT '',
    parts_json TEXT NOT NULL DEFAULT '[]',
    updated_at TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_doc_sources_status ON doc_sources(status, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_doc_sources_sha ON doc_sources(sha256);
CREATE TABLE IF NOT EXISTS import_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    status TEXT NOT NULL DEFAULT 'queued',
    roots_json TEXT NOT NULL DEFAULT '[]',
    options_json TEXT NOT NULL DEFAULT '{}',
    total INTEGER NOT NULL DEFAULT 0,
    scanned INTEGER NOT NULL DEFAULT 0,
    imported INTEGER NOT NULL DEFAULT 0,
    updated INTEGER NOT NULL DEFAULT 0,
    skipped INTEGER NOT NULL DEFAULT 0,
    failed INTEGER NOT NULL DEFAULT 0,
    current TEXT NOT NULL DEFAULT '',
    message TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT '',
    started_at TEXT NOT NULL DEFAULT '',
    finished_at TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_import_jobs_status ON import_jobs(status, id DESC);
CREATE TABLE IF NOT EXISTS library_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sha256 TEXT NOT NULL UNIQUE,
    kind TEXT NOT NULL DEFAULT 'other',
    title TEXT NOT NULL DEFAULT '',
    filename TEXT NOT NULL DEFAULT '',
    ext TEXT NOT NULL DEFAULT '',
    mime TEXT NOT NULL DEFAULT 'application/octet-stream',
    size INTEGER NOT NULL DEFAULT 0,
    summary TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT 'media',
    tags TEXT NOT NULL DEFAULT '',
    author TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT 'web',
    page_slug TEXT NOT NULL DEFAULT '',
    origin TEXT NOT NULL DEFAULT '',
    original_mode TEXT NOT NULL DEFAULT 'archive',
    meta_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_library_kind ON library_items(kind, id DESC);
CREATE INDEX IF NOT EXISTS idx_library_created ON library_items(id DESC);
CREATE INDEX IF NOT EXISTS idx_library_page ON library_items(page_slug);
"""

LIBRARY_FTS_SCHEMA = """
CREATE VIRTUAL TABLE IF NOT EXISTS library_fts USING fts5(
    title, summary, filename, tags, content='library_items', content_rowid='id', tokenize='trigram');
CREATE TRIGGER IF NOT EXISTS library_fts_ai AFTER INSERT ON library_items BEGIN
    INSERT INTO library_fts(rowid, title, summary, filename, tags)
    VALUES (new.id, new.title, new.summary, new.filename, new.tags); END;
CREATE TRIGGER IF NOT EXISTS library_fts_ad AFTER DELETE ON library_items BEGIN
    INSERT INTO library_fts(library_fts, rowid, title, summary, filename, tags)
    VALUES ('delete', old.id, old.title, old.summary, old.filename, old.tags); END;
CREATE TRIGGER IF NOT EXISTS library_fts_au AFTER UPDATE ON library_items BEGIN
    INSERT INTO library_fts(library_fts, rowid, title, summary, filename, tags)
    VALUES ('delete', old.id, old.title, old.summary, old.filename, old.tags);
    INSERT INTO library_fts(rowid, title, summary, filename, tags)
    VALUES (new.id, new.title, new.summary, new.filename, new.tags); END;
"""


class WikiStore:
    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        self._lock = threading.RLock()
        self.fts_enabled = False
        self.library_fts_enabled = False
        self.init_schema()

    def conn(self) -> sqlite3.Connection:
        c = sqlite3.connect(self.db_path, timeout=20.0)
        c.row_factory = sqlite3.Row
        try:
            c.execute("PRAGMA journal_mode=WAL")
            c.execute("PRAGMA busy_timeout=8000")
            c.execute("PRAGMA foreign_keys=ON")
        except Exception:  # noqa: BLE001
            pass
        return c

    def init_schema(self) -> None:
        with self._lock:
            c = self.conn()
            try:
                c.executescript(SCHEMA)
                # Lightweight in-place migration for databases created before
                # multi-part document import existed (v0.9.0).
                try:
                    cols = {r[1] for r in c.execute("PRAGMA table_info(doc_sources)").fetchall()}
                    if "parts_json" not in cols:
                        c.execute("ALTER TABLE doc_sources ADD COLUMN parts_json TEXT NOT NULL DEFAULT '[]'")
                except Exception:  # noqa: BLE001
                    pass
                self._init_fts(c)
                self._init_library_fts(c)
                c.commit()
            finally:
                c.close()

    def _init_fts(self, c: sqlite3.Connection) -> None:
        """Create a trigram FTS5 index for fast substring search (best effort)."""
        try:
            c.execute(
                "CREATE VIRTUAL TABLE IF NOT EXISTS pages_fts USING fts5("
                "title, content, summary, tags, content='pages', content_rowid='id', tokenize='trigram')")
            c.execute(
                "CREATE TRIGGER IF NOT EXISTS pages_fts_ai AFTER INSERT ON pages BEGIN "
                "INSERT INTO pages_fts(rowid, title, content, summary, tags) "
                "VALUES (new.id, new.title, new.content, new.summary, new.tags); END")
            c.execute(
                "CREATE TRIGGER IF NOT EXISTS pages_fts_ad AFTER DELETE ON pages BEGIN "
                "INSERT INTO pages_fts(pages_fts, rowid, title, content, summary, tags) "
                "VALUES ('delete', old.id, old.title, old.content, old.summary, old.tags); END")
            c.execute(
                "CREATE TRIGGER IF NOT EXISTS pages_fts_au AFTER UPDATE ON pages BEGIN "
                "INSERT INTO pages_fts(pages_fts, rowid, title, content, summary, tags) "
                "VALUES ('delete', old.id, old.title, old.content, old.summary, old.tags); "
                "INSERT INTO pages_fts(rowid, title, content, summary, tags) "
                "VALUES (new.id, new.title, new.content, new.summary, new.tags); END")
            n_pages = c.execute("SELECT COUNT(*) FROM pages").fetchone()[0]
            n_fts = c.execute("SELECT COUNT(*) FROM pages_fts").fetchone()[0]
            if int(n_pages) != int(n_fts):
                c.execute("INSERT INTO pages_fts(pages_fts) VALUES('rebuild')")
            self.fts_enabled = True
        except Exception:  # noqa: BLE001 - SQLite build may lack FTS5/trigram
            self.fts_enabled = False

    def _init_library_fts(self, c: sqlite3.Connection) -> None:
        """Trigram FTS index for the media/file library metadata (best effort)."""
        if not self.fts_enabled:
            self.library_fts_enabled = False
            return
        try:
            c.executescript(LIBRARY_FTS_SCHEMA)
            n_items = c.execute("SELECT COUNT(*) FROM library_items").fetchone()[0]
            n_fts = c.execute("SELECT COUNT(*) FROM library_fts").fetchone()[0]
            if int(n_items) != int(n_fts):
                c.execute("INSERT INTO library_fts(library_fts) VALUES('rebuild')")
            self.library_fts_enabled = True
        except Exception:  # noqa: BLE001 - degrade to LIKE search
            self.library_fts_enabled = False

    # ------------------------------------------------------------- helpers
    @staticmethod
    def row_to_dict(row: Optional[sqlite3.Row]) -> Optional[Dict[str, Any]]:
        if row is None:
            return None
        return {k: row[k] for k in row.keys()}

    @staticmethod
    def rows_to_dicts(rows) -> List[Dict[str, Any]]:
        return [{k: r[k] for k in r.keys()} for r in rows]

    def query(self, sql: str, params: tuple = ()) -> List[Dict[str, Any]]:
        c = self.conn()
        try:
            cur = c.execute(sql, params)
            return self.rows_to_dicts(cur.fetchall())
        finally:
            c.close()

    def query_one(self, sql: str, params: tuple = ()) -> Optional[Dict[str, Any]]:
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def execute(self, sql: str, params: tuple = ()) -> int:
        c = self.conn()
        try:
            cur = c.execute(sql, params)
            c.commit()
            return cur.lastrowid
        finally:
            c.close()

    def transaction(self) -> sqlite3.Connection:
        """Return a connection the caller commits/closes (used inside the lock)."""
        return self.conn()