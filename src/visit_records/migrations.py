"""SQLite schema for the private patient store.

This database is not the public trial index.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

MIGRATIONS: tuple[tuple[int, str], ...] = (
    (
        1,
        """
        CREATE TABLE users (
            username TEXT PRIMARY KEY,
            password_hash TEXT NOT NULL,
            password_salt TEXT NOT NULL,
            hash_params TEXT NOT NULL,
            role TEXT NOT NULL CHECK (role IN ('patient', 'provider')),
            patient_id TEXT,
            created_at TEXT NOT NULL
        );

        CREATE UNIQUE INDEX users_patient_id
            ON users(patient_id) WHERE patient_id IS NOT NULL;

        CREATE TABLE sessions (
            token TEXT PRIMARY KEY,
            username TEXT NOT NULL REFERENCES users(username),
            expires_at TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE patients (
            patient_id TEXT PRIMARY KEY,
            revision INTEGER NOT NULL,
            template_id TEXT,
            demographics TEXT NOT NULL,
            diagnosis TEXT,
            stage TEXT,
            biomarkers TEXT NOT NULL,
            medications TEXT NOT NULL,
            labs TEXT NOT NULL,
            units TEXT NOT NULL,
            dates TEXT NOT NULL,
            location TEXT NOT NULL,
            narrative TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE dependents (
            patient_id TEXT PRIMARY KEY REFERENCES patients(patient_id),
            confirmed_revision INTEGER,
            confirmed_at TEXT,
            confirmed_by TEXT,
            match_revision INTEGER,
            match_state TEXT,
            discussion_revision INTEGER,
            discussion_state TEXT
        );

        CREATE TABLE attachments (
            attachment_id TEXT PRIMARY KEY,
            patient_id TEXT NOT NULL REFERENCES patients(patient_id),
            original_name TEXT NOT NULL,
            content_type TEXT NOT NULL,
            content_hash TEXT NOT NULL,
            byte_size INTEGER NOT NULL,
            uploaded_at TEXT NOT NULL,
            uploaded_by TEXT NOT NULL,
            extracted_text TEXT NOT NULL,
            provenance TEXT NOT NULL,
            data BLOB NOT NULL
        );

        CREATE INDEX attachments_patient ON attachments(patient_id);
        """,
    ),
    (
        2,
        """
        CREATE TABLE saved_trials (
            patient_id TEXT NOT NULL,
            nct_id TEXT NOT NULL,
            title TEXT NOT NULL,
            saved_by TEXT NOT NULL,
            saved_at TEXT NOT NULL,
            PRIMARY KEY (patient_id, nct_id)
        );
        """,
    ),
)


@contextmanager
def connect(path: Path):
    """Open the patient store, apply migrations, and close the connection."""
    if ".trial_index" in Path(path).parts:
        raise RuntimeError("patient store must not be the public trial index")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        apply(conn)
        yield conn
    finally:
        conn.close()


def apply(conn: sqlite3.Connection) -> None:
    """Apply schema migrations once. Statements use no caller-supplied SQL."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            applied_at TEXT NOT NULL
        )
        """
    )
    have = {row[0] for row in conn.execute("SELECT version FROM schema_migrations")}
    applied_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for version, script in MIGRATIONS:
        if version in have:
            continue
        conn.executescript(script)
        conn.execute(
            "INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?)",
            (version, applied_at),
        )
