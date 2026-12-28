"""Transactional library transport, local lending, and reader notices."""

import sqlite3
from collections.abc import Callable
from dataclasses import asdict
from datetime import date, datetime, timedelta, timezone
from typing import TYPE_CHECKING

from .db import transaction
from .errors import Conflict, NotFound, PermissionDenied, ValidationError
from .integration import (
    advance_request,
    get_copy,
    get_request,
    mark_waitlist_notified,
    next_waitlist_entry,
    update_copy_location,
)
from .loan_policy import LoanPolicy
from .models import LoanRequest, RequestStatus, Role, Session
from .validation import check_id, clean_text

if TYPE_CHECKING:
    from .application import ApplicationService

_LOCAL_ZONE = timezone(timedelta(hours=8))
_NOW = "strftime('%Y-%m-%dT%H:%M:%fZ', 'now')"
_LENDER_ACTIONS = {"ship", "confirm-return", "cancel"}
_EITHER_LIBRARY_ACTIONS = {"incident", "resolve-incident"}
_TERMINAL_STATES = {"rejected", "cancelled", "returned_to_partner"}


def _today() -> date:
    return datetime.now(_LOCAL_ZONE).date()


def _date_taken(data: dict, today: date) -> date:
    # Each request binds a single physical copy.
    quantity = data.get("quantity", 1)
    if type(quantity) is not int or quantity != 1:
        raise ValidationError("每笔借还仅可登记 1 册复本。")
    value = data.get("date", today.isoformat())
    try:
        recorded = date.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise ValidationError("日期必须采用 YYYY-MM-DD 格式。") from exc
    if recorded.isoformat() != value:
        raise ValidationError("日期必须采用 YYYY-MM-DD 格式。")
    if recorded > today:
        raise ValidationError("登记日期不能晚于今天。")
    return recorded


def enqueue_notice(
    db: sqlite3.Connection,
    reader_id: int,
    kind: str,
    message: str,
    *,
    request_id: int | None = None,
    dedup_key: str,
) -> bool:
    """Store an in-app notification alongside the operation that triggered it."""
    inserted = db.execute(
        """INSERT INTO reader_notifications (reader_id, request_id, kind, message, dedup_key)
           VALUES (?, ?, ?, ?, ?) ON CONFLICT (dedup_key) DO NOTHING""",
        (reader_id, request_id, kind, message, dedup_key),
    )
    return inserted.rowcount == 1


def record_audit(
    db: sqlite3.Connection,
    actor_id: int,
    library_id: int | None,
    request_id: int,
    action: str,
    detail: str = "",
) -> None:
    db.execute(
        """INSERT INTO circulation_audit (actor_id, library_id, request_id, action, detail)
           VALUES (?, ?, ?, ?, ?)""",
        (actor_id, library_id, request_id, action, detail),
    )


def _shipment(db: sqlite3.Connection, request_id: int) -> sqlite3.Row | None:
    return db.execute("SELECT * FROM ill_shipments WHERE request_id = ?", (request_id,)).fetchone()


def _loan(db: sqlite3.Connection, request_id: int) -> sqlite3.Row | None:
    return db.execute("SELECT * FROM local_loans WHERE request_id = ?", (request_id,)).fetchone()


def _require_status(request: LoanRequest, expected: RequestStatus) -> None:
    if request.status != expected:
        raise Conflict(f"当前申请状态为 {request.status}，无法执行该操作。")


def _participating_libraries(request: LoanRequest) -> set[int]:
    return {request.lender_library_id, request.pickup_library_id}


def _action_library(request: LoanRequest, action: str) -> int:
    if action in _LENDER_ACTIONS:
        return request.lender_library_id
    return request.pickup_library_id


class CirculationService:
    def __init__(
        self,
        application: "ApplicationService",
        *,
        policy: LoanPolicy | None = None,
        today: Callable[[], date] | None = None,
    ):
        self.application = application
        self.policy = policy if policy is not None else LoanPolicy()
        self.today = today if today is not None else _today

    def details(self, session: Session, request_id: int) -> dict:
        actor = self.application.resolve_session(session)
        self.application.get_request_progress(actor, request_id)
        with transaction(self.application.db_path, write=False) as db:
            return self._details(db, actor, get_request(db, request_id))

    def _details(self, db: sqlite3.Connection, actor: Session, request: LoanRequest) -> dict:
        shipment = _shipment(db, request.id)
        loan = _loan(db, request.id)
        actions = []
        copies = []
        incidents = []
        if actor.role == Role.LIBRARIAN:
            incidents = [
                dict(row)
                for row in db.execute(
                    "SELECT * FROM circulation_incidents WHERE request_id = ? ORDER BY id",
                    (request.id,),
                )
            ]
            actions = self._available_actions(actor, request, shipment, loan, incidents)
            if "ship" in actions:
                rows = db.execute(
                    """SELECT id FROM book_copies
                       WHERE title_id = ? AND owner_library_id = ?
                         AND current_library_id = owner_library_id AND available = 1
                       ORDER BY id""",
                    (request.title_id, request.lender_library_id),
                )
                copies = [asdict(get_copy(db, row["id"])) for row in rows]
        return {
            "shipment": dict(shipment) if shipment else None,
            "loan": dict(loan) if loan else None,
            "actions": actions,
            "incidents": incidents,
            "copies": copies,
        }

    def _available_actions(self, actor, request, shipment, loan, incidents) -> list[str]:
        if actor.library_id is not None and actor.library_id not in _participating_libraries(
            request
        ):
            return []

        state = request.status
        active = state not in _TERMINAL_STATES
        has_incident = any(incident["closed_at"] is None for incident in incidents)
        only_incident_actions = ["incident"] if active else []
        if has_incident:
            only_incident_actions.append("resolve-incident")
        settle = []
        if loan and loan["fine_cents"] > 0 and loan["paid_at"] is None:
            if actor.library_id in (None, request.pickup_library_id):
                settle.append("settle-fine")
        if has_incident:
            return only_incident_actions + settle

        actions = {
            RequestStatus.REQUESTED: ["cancel"],
            RequestStatus.APPROVED: ["ship", "cancel"],
            RequestStatus.IN_TRANSIT: ["receive"] if shipment else [],
            RequestStatus.AVAILABLE_HERE: ["lend"] if shipment else [],
            RequestStatus.ON_LOAN: ["return"] if loan else [],
            RequestStatus.RETURN_PENDING: ["confirm-return"] if shipment else [],
        }.get(state, [])
        if state == RequestStatus.AVAILABLE_HERE and shipment and shipment["pickup_due_on"]:
            if shipment["pickup_due_on"] < self.today().isoformat():
                actions = ["return-unclaimed"]
        return (
            [
                action
                for action in actions
                if actor.library_id in (None, _action_library(request, action))
            ]
            + only_incident_actions
            + settle
        )

    def perform(self, session: Session, request_id: int, action: str, data: dict) -> dict:
        handlers = {
            "ship": self._ship,
            "receive": self._receive,
            "lend": self._lend,
            "return": self._return,
            "confirm-return": self._confirm_return,
            "return-unclaimed": self._return_unclaimed,
            "cancel": self._cancel,
            "incident": self._incident,
            "resolve-incident": self._resolve_incident,
            "settle-fine": self._settle_fine,
        }
        if not isinstance(action, str) or action not in handlers:
            raise ValidationError("无法识别该流转操作。")
        actor = self.application.require_librarian(session)
        with transaction(self.application.db_path) as db:
            request = get_request(db, request_id)
            library_id = self._authorized_library(actor, request, action, data.get("library_id"))
            if (
                action not in {*_EITHER_LIBRARY_ACTIONS, "settle-fine"}
                and db.execute(
                    """SELECT 1 FROM circulation_incidents
                   WHERE request_id = ? AND closed_at IS NULL LIMIT 1""",
                    (request_id,),
                ).fetchone()
            ):
                raise Conflict("该申请有待处理异常，请先完成异常处理。")
            detail = handlers[action](db, request, data)
            record_audit(db, actor.user_id, library_id, request_id, action, detail)
            updated = get_request(db, request_id)
            return {**self._details(db, actor, updated), "request": asdict(updated)}

    def _authorized_library(
        self, actor: Session, request: LoanRequest, action: str, actual_library: int | None
    ) -> int:
        participants = _participating_libraries(request)
        if actor.library_id is not None and actor.library_id not in participants:
            raise NotFound("未找到该申请。")
        if actual_library is not None:
            check_id(actual_library, "办理馆编号")
        if action in _EITHER_LIBRARY_ACTIONS:
            library_id = actual_library or actor.library_id or request.pickup_library_id
            if library_id not in participants:
                raise PermissionDenied("仅申请涉及的出借馆或取书馆可以处理异常。")
        else:
            library_id = _action_library(request, action)
            if actual_library is not None and actual_library != library_id:
                raise ValidationError("办理馆与申请指定馆不一致。")
        self.application.require_librarian(actor, library_id=library_id)
        return library_id

    def _ship(self, db, request, data) -> str:
        _require_status(request, RequestStatus.APPROVED)
        copy_id = data.get("copy_id")
        if copy_id is not None:
            check_id(copy_id, "复本编号")
        barcode = clean_text(data.get("barcode", ""), "复本条码", 80, allow_empty=True)
        tracking = clean_text(data.get("tracking", ""), "物流单号", 120, allow_empty=True)
        if barcode:
            row = db.execute(
                "SELECT id FROM book_copies WHERE owner_library_id = ? AND barcode = ?",
                (request.lender_library_id, barcode),
            ).fetchone()
            if row is None:
                raise NotFound("未找到该条码对应的复本。")
            if copy_id is not None and copy_id != row["id"]:
                raise ValidationError("复本编号和条码指向不同的复本。")
            copy_id = row["id"]
        if copy_id is None:
            raise ValidationError("请选择或扫描发运复本。")
        copy = get_copy(db, copy_id)
        if copy.title_id != request.title_id or copy.owner_library_id != request.lender_library_id:
            raise Conflict("该复本与申请的书目或出借馆不匹配。")
        if not copy.available or copy.current_library_id != request.lender_library_id:
            raise Conflict("该复本当前不在出借馆或已被占用。")
        try:
            db.execute(
                "INSERT INTO ill_shipments (request_id, copy_id, tracking) VALUES (?, ?, ?)",
                (request.id, copy.id, tracking),
            )
        except sqlite3.IntegrityError as exc:
            raise Conflict("该申请已发运，或复本已绑定到其他在途申请。") from exc
        update_copy_location(db, copy.id, current_library_id=None, available=False)
        detail = f"出借馆已发运复本 #{copy.id}。"
        advance_request(
            db,
            request.id,
            expected_status=request.status,
            new_status=RequestStatus.IN_TRANSIT,
            detail=detail,
        )
        return f"{detail} 物流单号 {tracking}。" if tracking else detail

    def _receive(self, db, request, data) -> str:
        _require_status(request, RequestStatus.IN_TRANSIT)
        shipment = _shipment(db, request.id)
        if not shipment or shipment["received_at"] is not None:
            raise Conflict("未找到待签收的发运记录。")
        copy = get_copy(db, shipment["copy_id"])
        if copy.current_library_id is not None or copy.available:
            raise Conflict("复本未处于运输中。")
        pickup_due_on = self.policy.pickup_due_on(self.today()).isoformat()
        db.execute(
            f"UPDATE ill_shipments SET received_at = {_NOW}, pickup_due_on = ? WHERE request_id = ?",
            (pickup_due_on, request.id),
        )
        update_copy_location(
            db, copy.id, current_library_id=request.pickup_library_id, available=False
        )
        detail = f"指定取书馆已签收，请最迟于 {pickup_due_on} 取书。"
        advance_request(
            db,
            request.id,
            expected_status=request.status,
            new_status=RequestStatus.AVAILABLE_HERE,
            detail=detail,
        )
        enqueue_notice(
            db,
            request.reader_id,
            "arrived",
            detail,
            request_id=request.id,
            dedup_key=f"request:{request.id}:arrived",
        )
        return detail

    def _lend(self, db, request, data) -> str:
        _require_status(request, RequestStatus.AVAILABLE_HERE)
        shipment = _shipment(db, request.id)
        if not shipment or not shipment["received_at"]:
            raise Conflict("取书馆尚未签收这册复本。")
        copy = get_copy(db, shipment["copy_id"])
        if copy.current_library_id != request.pickup_library_id or copy.available:
            raise Conflict("复本没有保留在指定取书馆。")
        today = self.today()
        if shipment["pickup_due_on"] and shipment["pickup_due_on"] < today.isoformat():
            raise Conflict("图书已过取书保留期，请先处理逾期未取。")
        borrowed_on = _date_taken(data, today)
        received_on = datetime.fromisoformat(shipment["received_at"]).astimezone(_LOCAL_ZONE).date()
        if borrowed_on < received_on:
            raise ValidationError("借出日期不能早于签收日期。")
        if db.execute(
            """SELECT 1 FROM local_loans loan
               JOIN loan_requests r ON r.id = loan.request_id
               WHERE r.reader_id = ? AND loan.fine_cents > 0 AND loan.paid_at IS NULL
               LIMIT 1""",
            (request.reader_id,),
        ).fetchone():
            raise Conflict("该读者有未结清的逾期费用，暂不可借。")
        due_on = self.policy.due_on(borrowed_on)
        db.execute(
            "INSERT INTO local_loans (request_id, borrowed_on, due_on) VALUES (?, ?, ?)",
            (request.id, borrowed_on.isoformat(), due_on.isoformat()),
        )
        detail = f"读者已取书，应最迟于 {due_on.isoformat()} 归还。"
        advance_request(
            db,
            request.id,
            expected_status=request.status,
            new_status=RequestStatus.ON_LOAN,
            detail=detail,
        )
        return detail

    def _return(self, db, request, data) -> str:
        _require_status(request, RequestStatus.ON_LOAN)
        loan = _loan(db, request.id)
        if not loan or loan["returned_on"] is not None:
            raise Conflict("未找到待归还的借阅记录。")
        returned_on = _date_taken(data, self.today())
        if returned_on < date.fromisoformat(loan["borrowed_on"]):
            raise ValidationError("归还日期不能早于借出日期。")
        fine = self.policy.late_fee_cents(date.fromisoformat(loan["due_on"]), returned_on)
        db.execute(
            "UPDATE local_loans SET returned_on = ?, fine_cents = ? WHERE request_id = ?",
            (returned_on.isoformat(), fine, request.id),
        )
        detail = "读者已还书，等待返还合作馆。"
        if fine:
            detail += f"逾期费用为 {fine // 100}.{fine % 100:02d} 元。"
            enqueue_notice(
                db,
                request.reader_id,
                "fine",
                detail,
                request_id=request.id,
                dedup_key=f"request:{request.id}:fine",
            )
        advance_request(
            db,
            request.id,
            expected_status=request.status,
            new_status=RequestStatus.RETURN_PENDING,
            detail=detail,
        )
        return detail

    def _return_unclaimed(self, db, request, data) -> str:
        _require_status(request, RequestStatus.AVAILABLE_HERE)
        shipment = _shipment(db, request.id)
        if not shipment or not shipment["pickup_due_on"]:
            raise Conflict("未找到签收后的取书保留期。")
        if shipment["pickup_due_on"] >= self.today().isoformat():
            raise Conflict("当前尚未超过取书保留期。")
        reason = clean_text(data.get("reason"), "退回原因", 250)
        detail = "超过取书保留期，图书将返还合作馆。"
        advance_request(
            db,
            request.id,
            expected_status=request.status,
            new_status=RequestStatus.RETURN_PENDING,
            detail=detail,
        )
        enqueue_notice(
            db,
            request.reader_id,
            "unclaimed-return",
            detail,
            request_id=request.id,
            dedup_key=f"request:{request.id}:unclaimed-return",
        )
        return reason

    def _confirm_return(self, db, request, data) -> str:
        _require_status(request, RequestStatus.RETURN_PENDING)
        shipment = _shipment(db, request.id)
        if not shipment or shipment["returned_at"] is not None:
            raise Conflict("未找到待返馆的发运记录。")
        copy = get_copy(db, shipment["copy_id"])
        if copy.current_library_id != request.pickup_library_id or copy.available:
            raise Conflict("复本未处于待返还合作馆的状态。")
        db.execute(
            f"UPDATE ill_shipments SET returned_at = {_NOW} WHERE request_id = ?", (request.id,)
        )
        update_copy_location(
            db, copy.id, current_library_id=request.lender_library_id, available=True
        )
        detail = "合作馆已签收返还的复本。"
        advance_request(
            db,
            request.id,
            expected_status=request.status,
            new_status=RequestStatus.RETURNED_TO_PARTNER,
            detail=detail,
        )

        entry = next_waitlist_entry(db, request.title_id, request.lender_library_id)
        if entry is not None:
            title = db.execute(
                "SELECT title FROM book_titles WHERE id = ?", (entry.title_id,)
            ).fetchone()
            lender = db.execute(
                "SELECT name FROM libraries WHERE id = ?", (entry.lender_library_id,)
            ).fetchone()
            enqueue_notice(
                db,
                entry.reader_id,
                "waitlist",
                f"《{title['title']}》已在{lender['name']}恢复可借，你的候补已排到队首。",
                dedup_key=f"waitlist:{entry.id}",
            )
            mark_waitlist_notified(db, entry.id)
        return detail

    def _cancel(self, db, request, data) -> str:
        if request.status not in {RequestStatus.REQUESTED, RequestStatus.APPROVED}:
            raise Conflict("只有尚未发运的申请可以取消。")
        if _shipment(db, request.id):
            raise Conflict("已发运的图书必须按返馆流程处理。")
        reason = clean_text(data.get("reason"), "取消原因", 250)
        detail = f"出借馆已取消申请。原因是{reason}。"
        advance_request(
            db,
            request.id,
            expected_status=request.status,
            new_status=RequestStatus.CANCELLED,
            detail=detail,
        )
        enqueue_notice(
            db,
            request.reader_id,
            "cancelled",
            detail,
            request_id=request.id,
            dedup_key=f"request:{request.id}:cancelled",
        )
        return reason

    def _incident(self, db, request, data) -> str:
        if request.status in _TERMINAL_STATES:
            raise Conflict("已办结的申请不能登记新的流转异常。")
        reason = clean_text(data.get("reason"), "异常说明", 500)
        db.execute(
            "INSERT INTO circulation_incidents (request_id, description) VALUES (?, ?)",
            (request.id, reason),
        )
        return reason

    def _resolve_incident(self, db, request, data) -> str:
        incident_id = data.get("incident_id")
        check_id(incident_id, "异常编号")
        reason = clean_text(data.get("reason"), "处理说明", 500)
        updated = db.execute(
            f"""UPDATE circulation_incidents SET closed_at = {_NOW}, resolution = ?
                WHERE id = ? AND request_id = ? AND closed_at IS NULL""",
            (reason, incident_id, request.id),
        )
        if updated.rowcount != 1:
            raise Conflict("未找到待处理的异常记录。")
        return reason

    def _settle_fine(self, db, request, data) -> str:
        loan = _loan(db, request.id)
        if not loan or loan["fine_cents"] <= 0 or loan["paid_at"] is not None:
            raise Conflict("该笔借阅没有待结清的逾期费用。")
        db.execute(f"UPDATE local_loans SET paid_at = {_NOW} WHERE request_id = ?", (request.id,))
        return "已登记线下逾期费用结清。"

    def workbench(self, session: Session) -> dict:
        actor = self.application.require_librarian(session)
        today = self.today().isoformat()
        counts = {status.value: 0 for status in RequestStatus}
        overdue = []
        unclaimed = []
        due_dates = {}
        with transaction(self.application.db_path, write=False) as db:
            rows = db.execute(
                """SELECT r.id, r.status, s.pickup_due_on, l.due_on,
                          r.pickup_library_id, l.returned_on
                   FROM loan_requests r
                   LEFT JOIN ill_shipments s ON s.request_id = r.id
                   LEFT JOIN local_loans l ON l.request_id = r.id
                   WHERE (? IS NULL OR r.lender_library_id = ? OR r.pickup_library_id = ?)
                   ORDER BY r.id""",
                (actor.library_id,) * 3,
            )
            for row in rows:
                counts[row["status"]] += 1
                if actor.library_id not in (None, row["pickup_library_id"]):
                    continue
                if row["status"] == RequestStatus.ON_LOAN and row["due_on"]:
                    due_dates[row["id"]] = row["due_on"]
                    if row["due_on"] < today and row["returned_on"] is None:
                        overdue.append(row["id"])
                if row["status"] == RequestStatus.AVAILABLE_HERE and row["pickup_due_on"]:
                    due_dates[row["id"]] = row["pickup_due_on"]
                    if row["pickup_due_on"] < today:
                        unclaimed.append(row["id"])
        counts["overdue"] = len(overdue)
        counts["unclaimed"] = len(unclaimed)
        return {
            "counts": counts,
            "overdue": overdue,
            "unclaimed": unclaimed,
            "due_dates": due_dates,
        }

    def audit(self, session: Session) -> list[dict]:
        actor = self.application.require_librarian(session)
        with transaction(self.application.db_path, write=False) as db:
            rows = db.execute(
                """SELECT a.*, u.username FROM circulation_audit a
                   JOIN users u ON u.id = a.actor_id
                   JOIN loan_requests r ON r.id = a.request_id
                   WHERE (? IS NULL OR r.lender_library_id = ? OR r.pickup_library_id = ?)
                   ORDER BY a.id DESC LIMIT 300""",
                (actor.library_id,) * 3,
            )
            return [dict(row) for row in rows]

    def _reader(self, session: Session) -> Session:
        actor = self.application.resolve_session(session)
        if actor.role != Role.READER:
            raise PermissionDenied("仅读者可查看个人通知。")
        return actor

    def list_notifications(self, session: Session) -> list[dict]:
        reader = self._reader(session)
        with transaction(self.application.db_path, write=False) as db:
            rows = db.execute(
                """SELECT id, kind, message, request_id, created_at, read_at
                   FROM reader_notifications WHERE reader_id = ?
                   ORDER BY id DESC""",
                (reader.user_id,),
            )
            return [dict(row) for row in rows]

    def mark_notification_read(self, session: Session, notification_id: int) -> dict:
        reader = self._reader(session)
        check_id(notification_id, "通知编号")
        with transaction(self.application.db_path) as db:
            result = db.execute(
                f"""UPDATE reader_notifications SET read_at = COALESCE(read_at, {_NOW})
                    WHERE id = ? AND reader_id = ?""",
                (notification_id, reader.user_id),
            )
            if result.rowcount != 1:
                raise NotFound("未找到该通知。")
            row = db.execute(
                """SELECT id, kind, message, request_id, created_at, read_at
                   FROM reader_notifications WHERE id = ?""",
                (notification_id,),
            ).fetchone()
            return dict(row)

    def refresh_reminders(self, session: Session | None = None) -> int:
        actor = self.application.require_librarian(session) if session is not None else None
        library_id = actor.library_id if actor else None
        today = self.today()
        soon = today + timedelta(days=3)
        created = 0
        with transaction(self.application.db_path) as db:
            due = db.execute(
                """SELECT r.id, r.reader_id, l.due_on
                   FROM local_loans l JOIN loan_requests r ON r.id = l.request_id
                   WHERE r.status = ? AND l.returned_on IS NULL AND l.due_on <= ?
                     AND (? IS NULL OR r.pickup_library_id = ?)""",
                (RequestStatus.ON_LOAN, soon.isoformat(), library_id, library_id),
            )
            for row in due:
                overdue = row["due_on"] < today.isoformat()
                kind = "overdue" if overdue else "due-soon"
                message = (
                    f"申请 #{row['id']} 已超过 {row['due_on']} 的还书期限，请尽快归还。"
                    if overdue
                    else f"申请 #{row['id']} 将于 {row['due_on']} 到期，请按时归还。"
                )
                created += enqueue_notice(
                    db,
                    row["reader_id"],
                    kind,
                    message,
                    request_id=row["id"],
                    dedup_key=f"request:{row['id']}:{kind}",
                )
            unclaimed = db.execute(
                """SELECT r.id, r.reader_id, s.pickup_due_on
                   FROM ill_shipments s JOIN loan_requests r ON r.id = s.request_id
                   WHERE r.status = ? AND s.pickup_due_on < ?
                     AND (? IS NULL OR r.pickup_library_id = ?)""",
                (RequestStatus.AVAILABLE_HERE, today.isoformat(), library_id, library_id),
            )
            for row in unclaimed:
                created += enqueue_notice(
                    db,
                    row["reader_id"],
                    "unclaimed",
                    f"申请 #{row['id']} 已超过 {row['pickup_due_on']} 的取书保留期，请联系取书馆。",
                    request_id=row["id"],
                    dedup_key=f"request:{row['id']}:unclaimed",
                )
        return created
