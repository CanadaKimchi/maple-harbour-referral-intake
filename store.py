"""SQLite storage for the local synthetic referral demo."""

import json
import sqlite3
from datetime import datetime, timezone
from uuid import uuid4

from flask import current_app, g


SCHEMA = """
CREATE TABLE IF NOT EXISTS referrals (
    reference TEXT PRIMARY KEY,
    patient TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'received' CHECK (status IN ('received', 'waiting', 'ready')),
    version INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY,
    reference TEXT NOT NULL REFERENCES referrals(reference),
    name TEXT NOT NULL,
    content BLOB NOT NULL,
    pages TEXT NOT NULL,
    page_count INTEGER NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS documents_by_referral ON documents(reference);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY,
    reference TEXT NOT NULL REFERENCES referrals(reference),
    title TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS events_by_referral ON events(reference);
CREATE TABLE IF NOT EXISTS demo_seed (id INTEGER PRIMARY KEY CHECK (id = 1));
"""


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def connect():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close(_error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def add_event(db, reference, title, at, note=""):
    db.execute(
        "INSERT INTO events (reference, title, note, created_at) VALUES (?, ?, ?, ?)",
        (reference, title, note, at),
    )


def add_document(db, reference, name, content, pages, at):
    db.execute(
        """INSERT INTO documents (reference, name, content, pages, page_count, created_at)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (reference, name, content, json.dumps(pages), len(pages), at),
    )


def add_referral(db, patient, name, content, pages):
    reference = f"MH-{uuid4().hex[:12].upper()}"
    at = timestamp()
    db.execute(
        "INSERT INTO referrals (reference, patient, created_at, updated_at) VALUES (?, ?, ?, ?)",
        (reference, patient, at, at),
    )
    add_document(db, reference, name, content, pages, at)
    add_event(db, reference, "Referral received", at, name)
    return reference


def initialize(seed_packets):
    db = connect()
    db.executescript(SCHEMA)
    with db:
        result = db.execute("INSERT OR IGNORE INTO demo_seed (id) VALUES (1)")
        if result.rowcount:
            for packet in seed_packets:
                add_referral(db, *packet)


def list_referrals(db):
    return db.execute(
        """SELECT r.*, (SELECT COUNT(*) FROM documents d WHERE d.reference = r.reference)
           AS document_count FROM referrals r ORDER BY r.created_at DESC, r.rowid DESC"""
    ).fetchall()


def referral_record(db, reference):
    return db.execute("SELECT * FROM referrals WHERE reference = ?", (reference,)).fetchone()


def referral_documents(db, reference):
    rows = db.execute(
        """SELECT id, name, pages, page_count, created_at FROM documents
           WHERE reference = ? ORDER BY id""",
        (reference,),
    )
    return [dict(row, pages=json.loads(row["pages"])) for row in rows]


def patient_records(db, patient, reference=None):
    query = """SELECT reference, status, updated_at FROM referrals WHERE patient = ?"""
    if reference is not None:
        return db.execute(query + " AND reference = ?", (patient, reference)).fetchall()
    return db.execute(query + " ORDER BY created_at DESC, rowid DESC", (patient,)).fetchall()
