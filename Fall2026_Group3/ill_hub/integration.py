"""Shared database operations for trusted module B and C code."""

import sqlite3

from .errors import Conflict, NotFound, ValidationError
from .models import BookCopy, LoanRequest, RequestStatus, WaitlistEntry
from .validation import check_id, clean_text

_NEXT_STATES = {
    RequestStatus.REQUESTED: {
        RequestStatus.APPROVED,
        RequestStatus.REJECTED,
        RequestStatus.CANCELLED,
    },
    RequestStatus.APPROVED: {RequestStatus.IN_TRANSIT, RequestStatus.CANCELLED},
    RequestStatus.IN_TRANSIT: {RequestStatus.AVAILABLE_HERE},
    RequestStatus.AVAILABLE_HERE: {RequestStatus.ON_LOAN, RequestStatus.RETURN_PENDING},
    RequestStatus.ON_LOAN: {RequestStatus.RETURN_PENDING},
    RequestStatus.RETURN_PENDING: {RequestStatus.RETURNED_TO_PARTNER},
}


def request_from_row(row: sqlite3.Row) -> LoanRequest:
    fields = dict(row)
    fields["status"] = RequestStatus(fields["status"])
    return LoanRequest(**fields)


def get_request(db: sqlite3.Connection, request_id: int) -> LoanRequest:
    check_id(request_id, "申请编号")
    row = db.execute("SELECT * FROM loan_requests WHERE id = ?", (request_id,)).fetchone()
    if row is None:
        raise NotFound("未找到该申请。")
    return request_from_row(row)


def advance_request(
    db: sqlite3.Connection,
    request_id: int,
    *,
    expected_status: RequestStatus,
    new_status: RequestStatus,
    detail: str = "",
) -> LoanRequest:
    """Advance the request and append a progress entry in the caller's transaction."""
    request = get_request(db, request_id)
    try:
        expected = RequestStatus(expected_status)
        target = RequestStatus(new_status)
    except ValueError as exc:
        raise ValidationError("申请状态无效。") from exc
    detail = clean_text(detail, "进度说明", 500, allow_empty=True)
    if request.status != expected or target not in _NEXT_STATES.get(expected, ()):
        raise Conflict(f"申请当前状态为 {request.status}，无法转为 {target}。")
    result = db.execute(
        "UPDATE loan_requests SET status = ? WHERE id = ? AND status = ?",
        (target, request_id, expected),
    )
    if result.rowcount != 1:
        raise Conflict("申请状态已变化，请刷新后重试。")
    record_request_event(db, request_id, target, detail)
    return get_request(db, request_id)


def record_request_event(
    db: sqlite3.Connection, request_id: int, status: RequestStatus, detail: str
) -> None:
    db.execute(
        "INSERT INTO request_events (request_id, status, detail) VALUES (?, ?, ?)",
        (request_id, status, detail),
    )


def get_copy(db: sqlite3.Connection, copy_id: int) -> BookCopy:
    check_id(copy_id, "复本编号")
    row = db.execute("SELECT * FROM book_copies WHERE id = ?", (copy_id,)).fetchone()
    if row is None:
        raise NotFound("未找到该复本。")
    return BookCopy(
        row["id"],
        row["title_id"],
        row["owner_library_id"],
        row["current_library_id"],
        bool(row["available"]),
        row["barcode"],
    )


def update_copy_location(
    db: sqlite3.Connection, copy_id: int, *, current_library_id: int | None, available: bool
) -> BookCopy:
    """Update the catalog after the calling module validates its business rules."""
    check_id(copy_id, "复本编号")
    if type(available) is not bool or (current_library_id is None and available):
        raise ValidationError("可借状态必须为布尔值，可借复本必须有所在馆。")
    if current_library_id is not None:
        check_id(current_library_id, "所在馆编号")
        library = db.execute(
            "SELECT id FROM libraries WHERE id = ?", (current_library_id,)
        ).fetchone()
        if library is None:
            raise NotFound("未找到该所在馆。")
    result = db.execute(
        "UPDATE book_copies SET current_library_id = ?, available = ? WHERE id = ?",
        (current_library_id, available, copy_id),
    )
    if result.rowcount != 1:
        raise NotFound("未找到该复本。")
    return get_copy(db, copy_id)


def has_lendable_copy(db: sqlite3.Connection, title_id: int, lender_library_id: int) -> bool:
    return (
        db.execute(
            """SELECT 1 FROM book_copies
           WHERE title_id = ? AND owner_library_id = ?
             AND current_library_id = owner_library_id AND available = 1
           LIMIT 1""",
            (title_id, lender_library_id),
        ).fetchone()
        is not None
    )


def next_waitlist_entry(
    db: sqlite3.Connection, title_id: int, lender_library_id: int
) -> WaitlistEntry | None:
    check_id(title_id, "书目编号")
    check_id(lender_library_id, "出借馆编号")
    if not has_lendable_copy(db, title_id, lender_library_id):
        return None
    row = db.execute(
        """SELECT * FROM waitlist_entries
           WHERE title_id = ? AND lender_library_id = ? AND notified_at IS NULL
           ORDER BY id LIMIT 1""",
        (title_id, lender_library_id),
    ).fetchone()
    return WaitlistEntry(**dict(row)) if row else None


def mark_waitlist_notified(db: sqlite3.Connection, entry_id: int) -> WaitlistEntry:
    """Record a successful notification of the queue head in the same transaction."""
    check_id(entry_id, "候补编号")
    row = db.execute("SELECT * FROM waitlist_entries WHERE id = ?", (entry_id,)).fetchone()
    if row is None:
        raise NotFound("未找到该候补记录。")
    entry = WaitlistEntry(**dict(row))
    if entry.notified_at is not None:
        return entry
    next_entry = next_waitlist_entry(db, entry.title_id, entry.lender_library_id)
    if next_entry is None or next_entry.id != entry.id:
        raise Conflict("当前没有可用复本，或该读者尚未排到队首。")
    db.execute(
        """UPDATE waitlist_entries SET notified_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
           WHERE id = ?""",
        (entry_id,),
    )
    row = db.execute("SELECT * FROM waitlist_entries WHERE id = ?", (entry_id,)).fetchone()
    return WaitlistEntry(**dict(row))
