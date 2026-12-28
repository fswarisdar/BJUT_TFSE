"""Persistent records for the movements of each physical copy."""

CIRCULATION_SCHEMA = """
CREATE TABLE IF NOT EXISTS ill_shipments (
    request_id INTEGER PRIMARY KEY REFERENCES loan_requests(id),
    copy_id INTEGER NOT NULL REFERENCES book_copies(id),
    tracking TEXT NOT NULL,
    shipped_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    received_at TEXT,
    pickup_due_on TEXT,
    returned_at TEXT
);

CREATE UNIQUE INDEX IF NOT EXISTS ill_active_shipment_copy
    ON ill_shipments(copy_id) WHERE returned_at IS NULL;

CREATE TABLE IF NOT EXISTS local_loans (
    request_id INTEGER PRIMARY KEY REFERENCES ill_shipments(request_id),
    borrowed_on TEXT NOT NULL,
    due_on TEXT NOT NULL CHECK (due_on >= borrowed_on),
    returned_on TEXT CHECK (returned_on >= borrowed_on),
    fine_cents INTEGER NOT NULL DEFAULT 0 CHECK (fine_cents >= 0),
    paid_at TEXT
);

CREATE INDEX IF NOT EXISTS open_loan_due_dates
    ON local_loans(due_on) WHERE returned_on IS NULL;

CREATE TABLE IF NOT EXISTS circulation_incidents (
    id INTEGER PRIMARY KEY,
    request_id INTEGER NOT NULL REFERENCES loan_requests(id),
    description TEXT NOT NULL,
    opened_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    closed_at TEXT,
    resolution TEXT
);

CREATE INDEX IF NOT EXISTS incidents_by_request
    ON circulation_incidents(request_id, closed_at);

CREATE TABLE IF NOT EXISTS circulation_audit (
    id INTEGER PRIMARY KEY,
    request_id INTEGER NOT NULL REFERENCES loan_requests(id),
    actor_id INTEGER NOT NULL REFERENCES users(id),
    library_id INTEGER REFERENCES libraries(id),
    action TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '',
    recorded_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE INDEX IF NOT EXISTS circulation_audit_by_request ON circulation_audit(request_id);

CREATE TABLE IF NOT EXISTS reader_notifications (
    id INTEGER PRIMARY KEY,
    reader_id INTEGER NOT NULL REFERENCES users(id),
    request_id INTEGER REFERENCES loan_requests(id),
    kind TEXT NOT NULL,
    message TEXT NOT NULL,
    dedup_key TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    read_at TEXT
);

CREATE INDEX IF NOT EXISTS notifications_by_reader ON reader_notifications(reader_id, id);
"""
