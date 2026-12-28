import hashlib
import secrets
import sqlite3
from pathlib import Path
from threading import Lock
from time import monotonic

from .catalog_data import import_copies, insert_title, title_fields
from .circulation import enqueue_notice, record_audit
from .db import initialize, transaction
from .errors import AuthenticationError, Conflict, NotFound, PermissionDenied, ValidationError
from .integration import (
    advance_request,
    get_copy,
    get_request,
    has_lendable_copy,
    record_request_event,
    request_from_row,
)
from .models import (
    BookCopy,
    BookTitle,
    CatalogHit,
    Library,
    LoanRequest,
    RequestEvent,
    RequestProgress,
    RequestStatus,
    Role,
    Session,
    User,
    WaitlistEntry,
)
from .validation import check_id, clean_text

_SESSION_SECONDS = 8 * 60 * 60


def _password_hash(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 600_000)


def _new_credentials(username: str, password: str) -> tuple[str, bytes, bytes]:
    username = clean_text(username, "用户名", 64)
    if not isinstance(password, str) or not 8 <= len(password) <= 128:
        raise ValidationError("密码长度必须为 8 至 128 个字符。")
    salt = secrets.token_bytes(16)
    return username, salt, _password_hash(password, salt)


def _check_library(db: sqlite3.Connection, library_id: int) -> None:
    check_id(library_id, "馆编号")
    if db.execute("SELECT 1 FROM libraries WHERE id = ?", (library_id,)).fetchone() is None:
        raise NotFound("未找到该图书馆。")


def _check_lender_catalog(db: sqlite3.Connection, title_id: int, lender_library_id: int) -> None:
    check_id(title_id, "书目编号")
    check_id(lender_library_id, "出借馆编号")
    row = db.execute(
        "SELECT 1 FROM book_copies WHERE title_id = ? AND owner_library_id = ? LIMIT 1",
        (title_id, lender_library_id),
    ).fetchone()
    if row is None:
        raise NotFound("未找到出借馆的该书目复本。")


class ApplicationService:
    def __init__(self, db_path: str | Path):
        if str(db_path) == ":memory:":
            raise ValidationError("请指定用于持久化的 SQLite 文件路径。")
        self.db_path = Path(db_path).resolve()
        initialize(self.db_path)
        self._sessions: dict[str, tuple[Session, float]] = {}
        self._session_lock = Lock()

    def create_initial_librarian(self, username: str, password: str) -> User:
        """Bootstrap a new deployment once via the local administrative entry point."""
        username, salt, password_hash = _new_credentials(username, password)
        with transaction(self.db_path) as db:
            if db.execute("SELECT 1 FROM users WHERE role = 'librarian'").fetchone():
                raise Conflict("初始馆员账号已创建。")
            result = db.execute(
                "INSERT INTO users (username, role, salt, password_hash) VALUES (?, ?, ?, ?)",
                (username, Role.LIBRARIAN, salt, password_hash),
            )
            return User(result.lastrowid, username, Role.LIBRARIAN)

    def login(self, username: str, password: str) -> Session:
        if not isinstance(username, str) or not isinstance(password, str):
            raise AuthenticationError("用户名或密码错误。")
        if len(username) > 64 or not 8 <= len(password) <= 128:
            raise AuthenticationError("用户名或密码错误。")
        with transaction(self.db_path, write=False) as db:
            user = db.execute(
                "SELECT * FROM users WHERE username = ?", (username.strip(),)
            ).fetchone()
        salt = user["salt"] if user else bytes(16)
        stored_hash = user["password_hash"] if user else bytes(32)
        valid_password = secrets.compare_digest(_password_hash(password, salt), stored_hash)
        if user is None or not valid_password:
            raise AuthenticationError("用户名或密码错误。")
        session = Session(
            secrets.token_urlsafe(32),
            user["id"],
            user["username"],
            Role(user["role"]),
            user["library_id"],
        )
        now = monotonic()
        with self._session_lock:
            self._sessions = {
                token: entry for token, entry in self._sessions.items() if entry[1] > now
            }
            self._sessions[session.token] = (session, now + _SESSION_SECONDS)
        return session

    def logout(self, session: Session) -> None:
        active = self.resolve_session(session)
        with self._session_lock:
            self._sessions.pop(active.token, None)

    def get_session(self, token: str) -> Session | None:
        with self._session_lock:
            entry = self._sessions.get(token)
            if entry is None:
                return None
            if entry[1] <= monotonic():
                del self._sessions[token]
                return None
            return entry[0]

    def resolve_session(self, session: Session, role: Role | None = None) -> Session:
        active = self.get_session(session.token) if isinstance(session, Session) else None
        if active is None:
            raise AuthenticationError("请先登录。")
        if role is not None and active.role != role:
            raise PermissionDenied("当前角色无权执行该操作。")
        return active

    def require_librarian(self, session: Session, library_id: int | None = None) -> Session:
        actor = self.resolve_session(session, Role.LIBRARIAN)
        if library_id is not None and actor.library_id not in (None, library_id):
            raise PermissionDenied("该操作只能由对应图书馆的馆员办理。")
        return actor

    def require_admin(self, session: Session) -> Session:
        actor = self.require_librarian(session)
        if actor.library_id is not None:
            raise PermissionDenied("该操作需要系统管理员权限。")
        return actor

    def register_reader(self, session: Session, username: str, password: str) -> User:
        self.require_librarian(session)
        return self._register_user(username, password, Role.READER)

    def register_librarian(
        self, session: Session, username: str, password: str, library_id: int
    ) -> User:
        self.require_admin(session)
        check_id(library_id, "馆编号")
        return self._register_user(username, password, Role.LIBRARIAN, library_id)

    def _register_user(
        self, username: str, password: str, role: Role, library_id: int | None = None
    ) -> User:
        username, salt, password_hash = _new_credentials(username, password)
        with transaction(self.db_path) as db:
            if library_id is not None:
                _check_library(db, library_id)
            try:
                result = db.execute(
                    """INSERT INTO users (username, role, salt, password_hash, library_id)
                       VALUES (?, ?, ?, ?, ?)""",
                    (username, role, salt, password_hash, library_id),
                )
            except sqlite3.IntegrityError as exc:
                raise Conflict("该用户名已存在。") from exc
            return User(result.lastrowid, username, role, library_id)

    def register_library(self, session: Session, name: str) -> Library:
        self.require_admin(session)
        name = clean_text(name, "馆名", 120)
        with transaction(self.db_path) as db:
            try:
                result = db.execute("INSERT INTO libraries (name) VALUES (?)", (name,))
            except sqlite3.IntegrityError as exc:
                raise Conflict("该馆名已存在。") from exc
            return Library(result.lastrowid, name)

    def list_libraries(self, session: Session) -> tuple[Library, ...]:
        self.resolve_session(session)
        with transaction(self.db_path, write=False) as db:
            return tuple(
                Library(**dict(row)) for row in db.execute("SELECT * FROM libraries ORDER BY id")
            )

    def register_title(
        self,
        session: Session,
        title: str,
        author: str,
        publisher: str = "",
        *,
        isbn: str = "",
        publication_year: int | None = None,
        edition: str = "",
    ) -> BookTitle:
        self.require_librarian(session)
        fields = title_fields(title, author, publisher, isbn, publication_year, edition)
        with transaction(self.db_path) as db:
            return insert_title(db, fields)

    def import_catalog(self, session: Session, library_id: int, csv_document: str) -> dict:
        check_id(library_id, "馆编号")
        self.require_librarian(session, library_id)
        with transaction(self.db_path) as db:
            _check_library(db, library_id)
            return import_copies(db, library_id, csv_document)

    def set_title_publisher(self, session: Session, title_id: int, publisher: str) -> BookTitle:
        self.require_admin(session)
        check_id(title_id, "书目编号")
        publisher = clean_text(publisher, "出版社", 160)
        with transaction(self.db_path) as db:
            result = db.execute(
                "UPDATE book_titles SET publisher = ? WHERE id = ?", (publisher, title_id)
            )
            if result.rowcount != 1:
                raise NotFound("未找到该书目。")
            row = db.execute("SELECT * FROM book_titles WHERE id = ?", (title_id,)).fetchone()
            return BookTitle(**dict(row))

    def list_titles(self, session: Session) -> tuple[BookTitle, ...]:
        self.resolve_session(session)
        with transaction(self.db_path, write=False) as db:
            rows = db.execute("SELECT * FROM book_titles ORDER BY id")
            return tuple(BookTitle(**dict(row)) for row in rows)

    def register_copy(
        self,
        session: Session,
        title_id: int,
        owner_library_id: int,
        *,
        current_library_id: int | None = None,
        available: bool = True,
        barcode: str = "",
    ) -> BookCopy:
        check_id(owner_library_id, "所属馆编号")
        self.require_librarian(session, owner_library_id)
        check_id(title_id, "书目编号")
        barcode = clean_text(barcode, "图书条码", 80, allow_empty=True)
        if type(available) is not bool:
            raise ValidationError("可借状态必须为布尔值。")
        if current_library_id is None:
            current_library_id = owner_library_id
        self.require_librarian(session, current_library_id)
        with transaction(self.db_path) as db:
            _check_library(db, owner_library_id)
            _check_library(db, current_library_id)
            if db.execute("SELECT 1 FROM book_titles WHERE id = ?", (title_id,)).fetchone() is None:
                raise NotFound("未找到该书目。")
            try:
                result = db.execute(
                    """INSERT INTO book_copies
                           (title_id, owner_library_id, current_library_id, available, barcode)
                       VALUES (?, ?, ?, ?, ?)""",
                    (title_id, owner_library_id, current_library_id, available, barcode),
                )
            except sqlite3.IntegrityError as exc:
                raise Conflict("所属馆已有此条码的复本。") from exc
            return get_copy(db, result.lastrowid)

    def search_catalog(self, session: Session, query: str) -> tuple[CatalogHit, ...]:
        self.resolve_session(session)
        query = clean_text(query, "检索词", 250).casefold()
        return self._catalog(query)

    def list_catalog(self, session: Session) -> tuple[CatalogHit, ...]:
        self.resolve_session(session)
        return self._catalog("")

    def _catalog(self, query: str) -> tuple[CatalogHit, ...]:
        matches = []
        with transaction(self.db_path, write=False) as db:
            rows = db.execute(
                """SELECT c.*, t.title, t.author, t.publisher, t.isbn, t.publication_year,
                          t.edition, owner.name AS owner_name,
                          current.name AS current_name
                   FROM book_copies c JOIN book_titles t ON c.title_id = t.id
                   JOIN libraries owner ON c.owner_library_id = owner.id
                   LEFT JOIN libraries current ON c.current_library_id = current.id
                   ORDER BY t.id, c.id"""
            )
            for row in rows:
                if all(query not in row[key].casefold() for key in ("title", "author")) and (
                    not row["isbn"] or query.replace("-", "").upper() != row["isbn"]
                ):
                    continue
                title = BookTitle(
                    row["title_id"],
                    row["title"],
                    row["author"],
                    row["publisher"],
                    row["isbn"],
                    row["publication_year"],
                    row["edition"],
                )
                owner = Library(row["owner_library_id"], row["owner_name"])
                current = None
                if row["current_library_id"] is not None:
                    current = Library(row["current_library_id"], row["current_name"])
                copy = BookCopy(
                    row["id"],
                    title.id,
                    owner.id,
                    row["current_library_id"],
                    bool(row["available"]),
                    row["barcode"],
                )
                matches.append(CatalogHit(title, copy, owner, current))
        return tuple(matches)

    def submit_request(
        self, session: Session, title_id: int, lender_library_id: int, pickup_library_id: int
    ) -> LoanRequest:
        reader = self.resolve_session(session, Role.READER)
        with transaction(self.db_path) as db:
            _check_lender_catalog(db, title_id, lender_library_id)
            _check_library(db, pickup_library_id)
            if lender_library_id == pickup_library_id:
                raise ValidationError("出借馆与取书馆必须不同。")
            result = db.execute(
                """INSERT INTO loan_requests
                       (reader_id, title_id, lender_library_id, pickup_library_id, status)
                   VALUES (?, ?, ?, ?, ?)""",
                (
                    reader.user_id,
                    title_id,
                    lender_library_id,
                    pickup_library_id,
                    RequestStatus.REQUESTED,
                ),
            )
            record_request_event(db, result.lastrowid, RequestStatus.REQUESTED, "读者提交申请。")
            return get_request(db, result.lastrowid)

    def review_request(
        self, session: Session, request_id: int, *, approve: bool, reason: str = ""
    ) -> LoanRequest:
        actor = self.require_librarian(session)
        if type(approve) is not bool:
            raise ValidationError("审批结果必须明确为批准或拒绝。")
        reason = clean_text(reason, "审批说明", 500, allow_empty=True)
        status = RequestStatus.APPROVED if approve else RequestStatus.REJECTED
        detail = reason or ("馆员批准申请。" if approve else "馆员拒绝申请。")
        with transaction(self.db_path) as db:
            request = get_request(db, request_id)
            self.require_librarian(actor, request.lender_library_id)
            reviewed = advance_request(
                db,
                request_id,
                expected_status=RequestStatus.REQUESTED,
                new_status=status,
                detail=detail,
            )
            record_audit(db, actor.user_id, request.lender_library_id, request_id, status, detail)
            enqueue_notice(
                db,
                request.reader_id,
                status,
                f"申请 #{request_id} {detail}",
                request_id=request_id,
                dedup_key=f"review:{request_id}",
            )
            return reviewed

    def get_request_progress(self, session: Session, request_id: int) -> RequestProgress:
        actor = self.resolve_session(session)
        check_id(request_id, "申请编号")
        with transaction(self.db_path, write=False) as db:
            if actor.role == Role.READER:
                row = db.execute(
                    "SELECT * FROM loan_requests WHERE id = ? AND reader_id = ?",
                    (request_id, actor.user_id),
                ).fetchone()
                if row is None:
                    raise NotFound("未找到该申请。")
                request = request_from_row(row)
            else:
                request = get_request(db, request_id)
                if actor.library_id not in (
                    None,
                    request.lender_library_id,
                    request.pickup_library_id,
                ):
                    raise NotFound("未找到该申请。")
            events = db.execute(
                "SELECT status, detail, recorded_at FROM request_events WHERE request_id = ? ORDER BY id",
                (request_id,),
            )
            return RequestProgress(
                request,
                tuple(
                    RequestEvent(RequestStatus(row["status"]), row["detail"], row["recorded_at"])
                    for row in events
                ),
            )

    def list_requests(
        self, session: Session, *, status: RequestStatus | None = None
    ) -> tuple[LoanRequest, ...]:
        actor = self.resolve_session(session)
        if status is not None:
            try:
                status = RequestStatus(status)
            except ValueError as exc:
                raise ValidationError("申请状态无效。") from exc
        reader_id = actor.user_id if actor.role == Role.READER else None
        library_id = actor.library_id
        with transaction(self.db_path, write=False) as db:
            rows = db.execute(
                """SELECT * FROM loan_requests
                   WHERE (? IS NULL OR reader_id = ?) AND (? IS NULL OR status = ?)
                     AND (? IS NULL OR lender_library_id = ? OR pickup_library_id = ?)
                   ORDER BY id""",
                (reader_id, reader_id, status, status, library_id, library_id, library_id),
            )
            return tuple(request_from_row(row) for row in rows)

    def join_waitlist(
        self, session: Session, title_id: int, lender_library_id: int
    ) -> WaitlistEntry:
        reader = self.resolve_session(session, Role.READER)
        with transaction(self.db_path) as db:
            _check_lender_catalog(db, title_id, lender_library_id)
            if has_lendable_copy(db, title_id, lender_library_id):
                raise Conflict("出借馆已有可借复本，可直接提交申请。")
            try:
                result = db.execute(
                    "INSERT INTO waitlist_entries (reader_id, title_id, lender_library_id) VALUES (?, ?, ?)",
                    (reader.user_id, title_id, lender_library_id),
                )
            except sqlite3.IntegrityError as exc:
                raise Conflict("你已加入该书目的候补队列。") from exc
            return WaitlistEntry(
                result.lastrowid, reader.user_id, title_id, lender_library_id, None
            )

    def list_waitlist(
        self, session: Session, title_id: int, lender_library_id: int
    ) -> tuple[WaitlistEntry, ...]:
        self.require_librarian(session, lender_library_id)
        with transaction(self.db_path, write=False) as db:
            _check_lender_catalog(db, title_id, lender_library_id)
            rows = db.execute(
                """SELECT * FROM waitlist_entries
                   WHERE title_id = ? AND lender_library_id = ? AND notified_at IS NULL
                   ORDER BY id""",
                (title_id, lender_library_id),
            )
            return tuple(WaitlistEntry(**dict(row)) for row in rows)

    def list_reader_waitlist(self, session: Session) -> tuple[WaitlistEntry, ...]:
        reader = self.resolve_session(session, Role.READER)
        with transaction(self.db_path, write=False) as db:
            rows = db.execute(
                "SELECT * FROM waitlist_entries WHERE reader_id = ? ORDER BY id",
                (reader.user_id,),
            )
            return tuple(WaitlistEntry(**dict(row)) for row in rows)
