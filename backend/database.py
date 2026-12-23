"""SQLite connection handling and schema creation."""
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

DEFAULT_DB = Path(__file__).resolve().parent.parent / "inventory.db"

CATEGORIES = ["Computer", "Projector", "Networking Device", "Laboratory Equipment", "Other"]
CONDITIONS = ["New", "Good", "Fair", "Needs Repair", "Damaged", "Retired"]
# Assets in these conditions cannot be given to staff.
NOT_ALLOCATABLE = ["Needs Repair", "Damaged", "Retired"]

SCHEMA = f"""
CREATE TABLE IF NOT EXISTS assets (
    asset_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_name    TEXT NOT NULL,
    category      TEXT NOT NULL CHECK (category IN ({",".join(f"'{c}'" for c in CATEGORIES)})),
    serial_number TEXT NOT NULL UNIQUE COLLATE NOCASE,
    purchase_date TEXT NOT NULL,
    condition     TEXT NOT NULL CHECK (condition IN ({",".join(f"'{c}'" for c in CONDITIONS)})),
    location      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS allocations (
    allocation_id INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_id      INTEGER NOT NULL REFERENCES assets(asset_id) ON DELETE RESTRICT,
    assigned_to   TEXT NOT NULL,
    assigned_date TEXT NOT NULL,
    return_date   TEXT CHECK (return_date IS NULL OR return_date >= assigned_date)
);

-- An asset can have only one open (not yet returned) allocation.
CREATE UNIQUE INDEX IF NOT EXISTS one_open_allocation
    ON allocations(asset_id) WHERE return_date IS NULL;

CREATE TABLE IF NOT EXISTS users (
    user_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE COLLATE NOCASE,
    full_name     TEXT NOT NULL,
    role          TEXT NOT NULL CHECK (role IN ('admin', 'staff')),
    salt          BLOB NOT NULL,
    password_hash BLOB NOT NULL
);

-- Only a hash of each login token is stored.
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    expires_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS activity_log (
    log_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    logged_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    username  TEXT NOT NULL,
    action    TEXT NOT NULL,
    details   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS maintenance_tickets (
    ticket_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_id    INTEGER NOT NULL REFERENCES assets(asset_id) ON DELETE RESTRICT,
    issue       TEXT NOT NULL,
    reported_by TEXT NOT NULL,
    opened_date TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'Open' CHECK (status IN ('Open', 'In Repair', 'Closed')),
    resolution  TEXT,
    closed_date TEXT
);

-- An asset can have only one unfinished ticket.
CREATE UNIQUE INDEX IF NOT EXISTS one_open_ticket
    ON maintenance_tickets(asset_id) WHERE status != 'Closed';
"""


def db_path() -> str:
    return os.environ.get("INVENTORY_DB", str(DEFAULT_DB))


@contextmanager
def connect():
    """Open a connection, commit on success, roll back on error, always close."""
    conn = sqlite3.connect(db_path())
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)
