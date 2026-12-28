from dataclasses import dataclass
from enum import StrEnum


class Role(StrEnum):
    READER = "reader"
    LIBRARIAN = "librarian"


class RequestStatus(StrEnum):
    REQUESTED = "requested"
    APPROVED = "approved"
    REJECTED = "rejected"
    CANCELLED = "cancelled"
    IN_TRANSIT = "in_transit"
    AVAILABLE_HERE = "available_here"
    ON_LOAN = "on_loan"
    RETURN_PENDING = "return_pending"
    RETURNED_TO_PARTNER = "returned_to_partner"


@dataclass(frozen=True)
class User:
    id: int
    username: str
    role: Role
    library_id: int | None = None


@dataclass(frozen=True)
class Session:
    token: str
    user_id: int
    username: str
    role: Role
    library_id: int | None = None


@dataclass(frozen=True)
class Library:
    id: int
    name: str


@dataclass(frozen=True)
class BookTitle:
    id: int
    title: str
    author: str
    publisher: str = ""
    isbn: str = ""
    publication_year: int | None = None
    edition: str = ""


@dataclass(frozen=True)
class BookCopy:
    id: int
    title_id: int
    owner_library_id: int
    current_library_id: int | None
    available: bool
    barcode: str = ""


@dataclass(frozen=True)
class CatalogHit:
    title: BookTitle
    copy: BookCopy
    owner_library: Library
    current_library: Library | None


@dataclass(frozen=True)
class LoanRequest:
    id: int
    reader_id: int
    title_id: int
    lender_library_id: int
    pickup_library_id: int
    status: RequestStatus


@dataclass(frozen=True)
class RequestEvent:
    status: RequestStatus
    detail: str
    recorded_at: str


@dataclass(frozen=True)
class RequestProgress:
    request: LoanRequest
    events: tuple[RequestEvent, ...]


@dataclass(frozen=True)
class WaitlistEntry:
    id: int
    reader_id: int
    title_id: int
    lender_library_id: int
    notified_at: str | None
