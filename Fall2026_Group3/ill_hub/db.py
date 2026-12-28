import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from .circulation_schema import CIRCULATION_SCHEMA
from .models import RequestStatus

_STATUS_VALUES = ", ".join(f"'{status.value}'" for status in RequestStatus)

_SCHEMA = f"""
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    role TEXT NOT NULL CHECK (role IN ('reader', 'librarian')),
    salt BLOB NOT NULL,
    password_hash BLOB NOT NULL
);

CREATE TABLE IF NOT EXISTS libraries (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS book_titles (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    author TEXT NOT NULL,
    publisher TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS book_copies (
    id INTEGER PRIMARY KEY,
    title_id INTEGER NOT NULL REFERENCES book_titles(id),
    owner_library_id INTEGER NOT NULL REFERENCES libraries(id),
    current_library_id INTEGER REFERENCES libraries(id),
    available INTEGER NOT NULL CHECK (available IN (0, 1)),
    CHECK (current_library_id IS NOT NULL OR available = 0)
);

CREATE INDEX IF NOT EXISTS book_copies_by_title_lender
    ON book_copies(title_id, owner_library_id);

CREATE TABLE IF NOT EXISTS loan_requests (
    id INTEGER PRIMARY KEY,
    reader_id INTEGER NOT NULL REFERENCES users(id),
    title_id INTEGER NOT NULL REFERENCES book_titles(id),
    lender_library_id INTEGER NOT NULL REFERENCES libraries(id),
    pickup_library_id INTEGER NOT NULL REFERENCES libraries(id),
    status TEXT NOT NULL CHECK (status IN ({_STATUS_VALUES})),
    CHECK (lender_library_id != pickup_library_id)
);

CREATE INDEX IF NOT EXISTS loan_requests_by_reader ON loan_requests(reader_id);

CREATE TABLE IF NOT EXISTS request_events (
    id INTEGER PRIMARY KEY,
    request_id INTEGER NOT NULL REFERENCES loan_requests(id),
    status TEXT NOT NULL CHECK (status IN ({_STATUS_VALUES})),
    detail TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE INDEX IF NOT EXISTS request_events_by_request ON request_events(request_id);

CREATE TABLE IF NOT EXISTS waitlist_entries (
    id INTEGER PRIMARY KEY,
    reader_id INTEGER NOT NULL REFERENCES users(id),
    title_id INTEGER NOT NULL REFERENCES book_titles(id),
    lender_library_id INTEGER NOT NULL REFERENCES libraries(id),
    notified_at TEXT
);

CREATE UNIQUE INDEX IF NOT EXISTS waitlist_active_reader
    ON waitlist_entries(title_id, lender_library_id, reader_id)
    WHERE notified_at IS NULL;
"""


@contextmanager
def transaction(db_path: str | Path, *, write: bool = True) -> Iterator[sqlite3.Connection]:
    """Open a file-backed transaction. Set write=False for a read snapshot."""
    db = sqlite3.connect(db_path, isolation_level=None)
    try:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        if not write:
            db.execute("PRAGMA query_only = ON")
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        with db:
            yield db
    finally:
        db.close()


def initialize(db_path: str | Path) -> None:
    db = sqlite3.connect(db_path)
    try:
        with db:
            db.executescript(f"BEGIN IMMEDIATE;\n{_SCHEMA}\n{CIRCULATION_SCHEMA}")
            _add_columns(db, "users", {"library_id": "INTEGER REFERENCES libraries(id)"})
            _add_columns(
                db,
                "book_titles",
                {
                    "publisher": "TEXT NOT NULL DEFAULT ''",
                    "isbn": "TEXT NOT NULL DEFAULT ''",
                    "publication_year": "INTEGER",
                    "edition": "TEXT NOT NULL DEFAULT ''",
                },
            )
            _add_columns(db, "book_copies", {"barcode": "TEXT NOT NULL DEFAULT ''"})
            _extend_request_status(db)
            db.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS titles_by_isbn ON book_titles(isbn) WHERE isbn != ''"
            )
            db.execute(
                """CREATE UNIQUE INDEX IF NOT EXISTS copies_by_barcode
                   ON book_copies(owner_library_id, barcode) WHERE barcode != ''"""
            )
    finally:
        db.close()


def _add_columns(db: sqlite3.Connection, table: str, additions: dict[str, str]) -> None:
    columns = {column[1] for column in db.execute(f"PRAGMA table_info({table})")}
    for name, definition in additions.items():
        if name not in columns:
            db.execute(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")


def _extend_request_status(db: sqlite3.Connection) -> None:
    for table in ("loan_requests", "request_events"):
        definition = db.execute(
            "SELECT sql FROM sqlite_master WHERE name = ? AND type = 'table'", (table,)
        ).fetchone()[0]
        if "'cancelled'" in definition:
            continue
        old_statuses = definition.partition("CHECK (status IN (")[2].partition("))")[0]
        updated = definition.replace(old_statuses, _STATUS_VALUES, 1)
        replacement = f"replacement_{table}"
        db.execute(f"CREATE TABLE {replacement}" + updated[updated.index("(") :])
        db.execute(f"INSERT INTO {replacement} SELECT * FROM {table}")
        db.execute(f"DROP TABLE {table}")
        db.execute(f"ALTER TABLE {replacement} RENAME TO {table}")
    db.execute("CREATE INDEX IF NOT EXISTS loan_requests_by_reader ON loan_requests(reader_id)")
    db.execute("CREATE INDEX IF NOT EXISTS request_events_by_request ON request_events(request_id)")
