import sqlite3
from contextlib import closing
from dataclasses import replace

import pytest

from ill_hub import (
    ApplicationService,
    AuthenticationError,
    Conflict,
    NotFound,
    PermissionDenied,
    RequestStatus,
    Role,
    ValidationError,
)
from ill_hub.db import transaction
from ill_hub.integration import (
    advance_request,
    mark_waitlist_notified,
    next_waitlist_entry,
    update_copy_location,
)


@pytest.fixture
def database(tmp_path):
    return tmp_path / "ill.sqlite3"


@pytest.fixture
def application(database):
    return ApplicationService(database)


@pytest.fixture
def librarian(application):
    application.create_initial_librarian("staff", "staff-pass")
    return application.login("staff", "staff-pass")


@pytest.fixture
def readers(application, librarian):
    application.register_reader(librarian, "reader-1", "reader-one-pass")
    application.register_reader(librarian, "reader-2", "reader-two-pass")
    return (
        application.login("reader-1", "reader-one-pass"),
        application.login("reader-2", "reader-two-pass"),
    )


@pytest.fixture
def collection(application, librarian):
    lender = application.register_library(librarian, "合作馆")
    pickup = application.register_library(librarian, "取书馆")
    title = application.register_title(librarian, "Software Engineering", "Ian Sommerville")
    return title, lender, pickup


@pytest.fixture
def catalog(application, librarian, collection):
    title, lender, pickup = collection
    lendable = application.register_copy(librarian, title.id, lender.id)
    unavailable = application.register_copy(librarian, title.id, pickup.id, available=False)
    return title, lender, pickup, lendable, unavailable


def test_t01_login_roles_and_logout(application, librarian, readers):
    first_reader, second_reader = readers
    assert librarian.role is Role.LIBRARIAN
    assert first_reader.role is Role.READER
    assert second_reader.role is Role.READER
    assert first_reader.user_id != second_reader.user_id

    with pytest.raises(AuthenticationError):
        application.login("reader-1", "incorrect-password")
    with pytest.raises(AuthenticationError):
        application.login("unknown-reader", "incorrect-password")

    application.logout(first_reader)
    with pytest.raises(AuthenticationError):
        application.list_requests(first_reader)


def test_reader_registration_and_catalog_edits_require_librarian(application, readers):
    reader, _ = readers
    with pytest.raises(PermissionDenied):
        application.register_reader(reader, "another-reader", "another-password")
    with pytest.raises(PermissionDenied):
        application.register_library(reader, "未授权的图书馆")
    with pytest.raises(PermissionDenied):
        application.register_title(reader, "未授权的书目", "测试作者")


def test_t01_reader_cannot_review_or_view_another_readers_request(
    application, librarian, readers, catalog
):
    title, lender, pickup, _, _ = catalog
    first_reader, second_reader = readers
    first_request = application.submit_request(first_reader, title.id, lender.id, pickup.id)
    second_request = application.submit_request(second_reader, title.id, lender.id, pickup.id)

    with pytest.raises(PermissionDenied):
        application.review_request(first_reader, first_request.id, approve=True)
    with pytest.raises(PermissionDenied):
        claimed_librarian = replace(first_reader, role=Role.LIBRARIAN)
        application.review_request(claimed_librarian, first_request.id, approve=True)
    with pytest.raises(NotFound) as hidden:
        application.get_request_progress(second_reader, first_request.id)
    unknown_request_id = max(first_request.id, second_request.id) + 1
    with pytest.raises(NotFound) as missing:
        application.get_request_progress(second_reader, unknown_request_id)
    assert str(hidden.value) == str(missing.value)

    progress = application.get_request_progress(first_reader, first_request.id)
    assert progress.request.status is RequestStatus.REQUESTED
    assert [event.status for event in progress.events] == [RequestStatus.REQUESTED]
    assert application.list_requests(first_reader) == (first_request,)
    assert application.list_requests(second_reader) == (second_request,)
    assert {request.id for request in application.list_requests(librarian)} == {
        first_request.id,
        second_request.id,
    }


def test_t02_catalog_search_distinguishes_copies_at_different_libraries(
    application, readers, catalog
):
    title, lender, pickup, lendable, unavailable = catalog
    reader, _ = readers
    expected = {
        lendable.id: (title.id, lender.id, lender.id, True),
        unavailable.id: (title.id, pickup.id, pickup.id, False),
    }

    for query in ("Engineering", "Sommerville"):
        results = application.search_catalog(reader, query)
        assert {
            hit.copy.id: (
                hit.title.id,
                hit.owner_library.id,
                hit.current_library.id,
                hit.copy.available,
            )
            for hit in results
        } == expected

    assert application.search_catalog(reader, "no-such-book") == ()


def test_t02_submit_and_approve_a_request_for_transport(application, librarian, readers, catalog):
    title, lender, pickup, _, _ = catalog
    reader, _ = readers
    request = application.submit_request(reader, title.id, lender.id, pickup.id)
    assert request.reader_id == reader.user_id
    assert request.title_id == title.id
    assert request.lender_library_id == lender.id
    assert request.pickup_library_id == pickup.id
    assert request.status is RequestStatus.REQUESTED

    approved = application.review_request(librarian, request.id, approve=True)
    assert approved.id == request.id
    assert approved.status is RequestStatus.APPROVED
    assert application.list_requests(librarian, status=RequestStatus.APPROVED) == (approved,)
    progress = application.get_request_progress(reader, request.id)
    assert [event.status for event in progress.events] == [
        RequestStatus.REQUESTED,
        RequestStatus.APPROVED,
    ]


def test_cannot_submit_a_request_with_invalid_libraries(application, librarian, readers, catalog):
    title, lender, pickup, _, _ = catalog
    reader, _ = readers
    unknown_library = max(lender.id, pickup.id) + 100
    empty_lender = application.register_library(librarian, "无此馆藏的图书馆")

    with pytest.raises(NotFound):
        application.submit_request(reader, title.id, lender.id, unknown_library)
    with pytest.raises(ValidationError):
        application.submit_request(reader, title.id, lender.id, lender.id)
    with pytest.raises(NotFound):
        application.submit_request(reader, title.id, empty_lender.id, pickup.id)

    assert application.list_requests(reader) == ()


def test_rejected_requests_preserve_the_reason_and_do_not_enter_shipping(
    application, librarian, readers, catalog
):
    title, lender, pickup, _, _ = catalog
    reader, _ = readers
    request = application.submit_request(reader, title.id, lender.id, pickup.id)
    reason = "合作馆暂不外借"
    denied = application.review_request(librarian, request.id, approve=False, reason=reason)
    assert denied.status is RequestStatus.REJECTED

    with pytest.raises(Conflict):
        application.review_request(librarian, request.id, approve=True)

    assert application.list_requests(librarian, status=RequestStatus.APPROVED) == ()
    progress = application.get_request_progress(reader, request.id)
    assert progress.request == denied
    assert [event.status for event in progress.events] == [
        RequestStatus.REQUESTED,
        RequestStatus.REJECTED,
    ]
    assert progress.events[-1].detail == reason


def test_t08_waitlist_selects_fifo_for_one_lender_and_advances_after_notification(
    database, application, readers, catalog
):
    title, lender, pickup, available_copy, unavailable_copy = catalog
    first_reader, second_reader = readers

    with pytest.raises(Conflict):
        application.join_waitlist(first_reader, title.id, lender.id)

    first = application.join_waitlist(first_reader, title.id, pickup.id)
    with pytest.raises(Conflict):
        application.join_waitlist(first_reader, title.id, pickup.id)
    second = application.join_waitlist(second_reader, title.id, pickup.id)
    assert first.id != second.id
    assert first.notified_at is None
    assert second.notified_at is None

    with transaction(database) as connection:
        assert next_waitlist_entry(connection, title.id, pickup.id) is None
        update_copy_location(
            connection,
            available_copy.id,
            current_library_id=pickup.id,
            available=True,
        )
        assert next_waitlist_entry(connection, title.id, pickup.id) is None
        update_copy_location(
            connection,
            unavailable_copy.id,
            current_library_id=lender.id,
            available=True,
        )
        assert next_waitlist_entry(connection, title.id, pickup.id) is None
        update_copy_location(
            connection,
            unavailable_copy.id,
            current_library_id=pickup.id,
            available=True,
        )
        candidate = next_waitlist_entry(connection, title.id, pickup.id)
        assert candidate == first
        assert candidate.reader_id == first_reader.user_id
        assert candidate.lender_library_id == pickup.id
        assert candidate.title_id == title.id
        with pytest.raises(Conflict):
            mark_waitlist_notified(connection, second.id)
        notified = mark_waitlist_notified(connection, candidate.id)
        assert notified.notified_at is not None
        assert mark_waitlist_notified(connection, candidate.id) == notified
        assert next_waitlist_entry(connection, title.id, pickup.id) == second


def test_b_c_status_updates_are_visible_in_the_readers_progress(
    database, application, librarian, readers, catalog
):
    title, lender, pickup, copy, _ = catalog
    reader, _ = readers
    request = application.submit_request(reader, title.id, lender.id, pickup.id)
    application.review_request(librarian, request.id, approve=True)

    steps = (
        (RequestStatus.IN_TRANSIT, None, False, "合作馆发运"),
        (RequestStatus.AVAILABLE_HERE, pickup.id, False, "取书馆签收"),
        (RequestStatus.ON_LOAN, pickup.id, False, "读者取书"),
        (RequestStatus.RETURN_PENDING, pickup.id, False, "等待返送合作馆"),
        (RequestStatus.RETURNED_TO_PARTNER, lender.id, True, "合作馆收到返还"),
    )
    previous = RequestStatus.APPROVED
    for status, location, available, detail in steps:
        with transaction(database) as connection:
            advance_request(
                connection, request.id, expected_status=previous, new_status=status, detail=detail
            )
            update_copy_location(
                connection, copy.id, current_library_id=location, available=available
            )
        progress = application.get_request_progress(reader, request.id)
        assert progress.request.status is status
        assert progress.events[-1].detail == detail
        [hit] = (
            hit for hit in application.search_catalog(reader, title.title) if hit.copy.id == copy.id
        )
        assert hit.copy.owner_library_id == lender.id
        assert hit.copy.current_library_id == location
        assert hit.copy.available is available
        previous = status

    assert [event.status for event in progress.events] == [
        RequestStatus.REQUESTED,
        RequestStatus.APPROVED,
        *(status for status, _, _, _ in steps),
    ]


def test_invalid_transport_transition_rolls_back_copy_and_progress_changes(
    database, application, readers, catalog
):
    title, lender, pickup, copy, _ = catalog
    reader, _ = readers
    request = application.submit_request(reader, title.id, lender.id, pickup.id)

    with pytest.raises(Conflict), transaction(database) as connection:
        update_copy_location(connection, copy.id, current_library_id=pickup.id, available=False)
        advance_request(
            connection,
            request.id,
            expected_status=RequestStatus.APPROVED,
            new_status=RequestStatus.IN_TRANSIT,
        )

    [hit] = (
        hit for hit in application.search_catalog(reader, title.title) if hit.copy.id == copy.id
    )
    assert hit.copy == copy
    progress = application.get_request_progress(reader, request.id)
    assert progress.request.status is RequestStatus.REQUESTED
    assert len(progress.events) == 1


def test_requests_and_waitlist_survive_reopening_database(
    database, application, librarian, readers, catalog
):
    title, lender, pickup, _, unavailable_copy = catalog
    first_reader, second_reader = readers
    request = application.submit_request(first_reader, title.id, lender.id, pickup.id)
    approved = application.review_request(librarian, request.id, approve=True)
    first = application.join_waitlist(first_reader, title.id, pickup.id)
    second = application.join_waitlist(second_reader, title.id, pickup.id)

    reopened = ApplicationService(database)
    reopened_reader = reopened.login("reader-1", "reader-one-pass")
    progress = reopened.get_request_progress(reopened_reader, request.id)
    assert progress.request == approved
    assert [event.status for event in progress.events] == [
        RequestStatus.REQUESTED,
        RequestStatus.APPROVED,
    ]
    with transaction(database) as connection:
        update_copy_location(
            connection, unavailable_copy.id, current_library_id=pickup.id, available=True
        )
        assert next_waitlist_entry(connection, title.id, pickup.id) == first
        mark_waitlist_notified(connection, first.id)

    with transaction(database) as connection:
        assert next_waitlist_entry(connection, title.id, pickup.id) == second


def test_existing_database_adds_publisher_without_changing_catalog_or_requests(
    database, application, librarian, readers, catalog
):
    title, lender, pickup, available, unavailable = catalog
    reader, _ = readers
    request = application.submit_request(reader, title.id, lender.id, pickup.id)
    application.review_request(librarian, request.id, approve=True)
    previous_progress = application.get_request_progress(reader, request.id)
    entry = application.join_waitlist(reader, title.id, pickup.id)

    # Rebuild the pre-publisher table while preserving rows that reference its title ID.
    with closing(sqlite3.connect(database)) as connection:
        connection.executescript("""
            PRAGMA foreign_keys = OFF;
            BEGIN;
            CREATE TABLE legacy_book_titles (
                id INTEGER PRIMARY KEY,
                title TEXT NOT NULL,
                author TEXT NOT NULL
            );
            INSERT INTO legacy_book_titles SELECT id, title, author FROM book_titles;
            DROP TABLE book_titles;
            ALTER TABLE legacy_book_titles RENAME TO book_titles;
            COMMIT;
        """)

    reopened = ApplicationService(database)
    reopened_reader = reopened.login("reader-1", "reader-one-pass")
    reopened_librarian = reopened.login("staff", "staff-pass")
    hits = reopened.search_catalog(reopened_reader, title.author)
    assert [hit.copy for hit in hits] == [available, unavailable]
    assert [hit.title for hit in hits] == [title, title]
    assert all(hit.title.publisher == "" for hit in hits)
    assert reopened.get_request_progress(reopened_reader, request.id) == previous_progress
    assert reopened.list_waitlist(reopened_librarian, title.id, pickup.id) == (entry,)

    corrected = reopened.set_title_publisher(reopened_librarian, title.id, "  电子工业出版社  ")
    assert corrected == replace(title, publisher="电子工业出版社")
    reopened_again = ApplicationService(database)
    reader_again = reopened_again.login("reader-1", "reader-one-pass")
    assert reopened_again.list_titles(reader_again) == (corrected,)
    assert reopened_again.get_request_progress(reader_again, request.id) == previous_progress
