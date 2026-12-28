from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

import pytest

from ill_hub import ApplicationService, Conflict, NotFound, PermissionDenied, ValidationError
from ill_hub.circulation import CirculationService, _today
from ill_hub.db import transaction
from ill_hub.integration import get_copy


@pytest.fixture
def pilot(tmp_path):
    app = ApplicationService(tmp_path / "pilot.sqlite3")
    app.create_initial_librarian("system", "demo-system")
    admin = app.login("system", "demo-system")
    lender = app.register_library(admin, "出借馆")
    pickup = app.register_library(admin, "取书馆")
    other = app.register_library(admin, "无关馆")
    for username, library in [("lending", lender), ("receiving", pickup), ("outsider", other)]:
        app.register_librarian(admin, username, f"{username}-password", library.id)
    for username in ("reader", "waiting"):
        app.register_reader(admin, username, f"{username}-password")
    title = app.register_title(admin, "软件工程", "测试作者")
    copy = app.register_copy(admin, title.id, lender.id, barcode="BOOK-1")
    # Real libraries can reuse the same local accession number.
    app.register_copy(admin, title.id, pickup.id, barcode="BOOK-1")
    return {
        "app": app,
        "admin": admin,
        "lending": app.login("lending", "lending-password"),
        "receiving": app.login("receiving", "receiving-password"),
        "outsider": app.login("outsider", "outsider-password"),
        "reader": app.login("reader", "reader-password"),
        "waiting": app.login("waiting", "waiting-password"),
        "lender": lender,
        "pickup": pickup,
        "other": other,
        "title": title,
        "copy": copy,
    }


def approved(pilot, title=None):
    title = title or pilot["title"]
    request = pilot["app"].submit_request(
        pilot["reader"], title.id, pilot["lender"].id, pilot["pickup"].id
    )
    pilot["app"].review_request(pilot["lending"], request.id, approve=True)
    return request.id


def test_complete_flow_has_one_shipment_and_notifies_fifo(pilot):
    app = pilot["app"]
    service = CirculationService(app)
    request_id = approved(pilot)
    lender = pilot["lending"]
    pickup = pilot["receiving"]
    reader = pilot["reader"]
    with pytest.raises(NotFound):
        service.details(pilot["outsider"], request_id)
    assert "ship" in service.details(lender, request_id)["actions"]
    assert "ship" not in service.details(pickup, request_id)["actions"]
    assert not service.details(reader, request_id)["actions"]

    with pytest.raises(PermissionDenied):
        service.perform(pickup, request_id, "ship", {"barcode": "BOOK-1"})
    shipped = service.perform(lender, request_id, "ship", {"barcode": "BOOK-1", "tracking": "T01"})
    assert shipped["request"]["status"] == "in_transit"
    assert shipped["shipment"]["copy_id"] == pilot["copy"].id
    assert shipped["shipment"]["tracking"] == "T01"
    with pytest.raises(Conflict):
        service.perform(lender, request_id, "ship", {"barcode": "BOOK-1"})
    with pytest.raises(Conflict):
        service.perform(pickup, request_id, "lend", {})
    with pytest.raises(ValidationError):
        service.perform(pilot["admin"], request_id, "receive", {"library_id": pilot["other"].id})
    with pytest.raises(PermissionDenied):
        service.perform(lender, request_id, "receive", {})
    assert service.details(lender, request_id)["shipment"]["received_at"] is None
    with transaction(app.db_path, write=False) as db:
        assert db.execute("SELECT COUNT(*) FROM ill_shipments").fetchone()[0] == 1
        assert get_copy(db, pilot["copy"].id).current_library_id is None
        assert db.execute("SELECT COUNT(*) FROM local_loans").fetchone()[0] == 0

    app.join_waitlist(pilot["waiting"], pilot["title"].id, pilot["lender"].id)
    accepted = service.perform(pickup, request_id, "receive", {"library_id": pilot["pickup"].id})
    assert accepted["request"]["status"] == "available_here"
    notification = next(
        item for item in service.list_notifications(reader) if item["kind"] == "arrived"
    )
    with pytest.raises(NotFound):
        service.mark_notification_read(pilot["waiting"], notification["id"])
    assert service.mark_notification_read(reader, notification["id"])["read_at"]
    service.perform(pickup, request_id, "lend", {})
    service.perform(pickup, request_id, "return", {})
    returned = service.perform(lender, request_id, "confirm-return", {})
    assert returned["request"]["status"] == "returned_to_partner"
    with transaction(app.db_path, write=False) as db:
        actual = get_copy(db, pilot["copy"].id)
    assert actual.available and actual.current_library_id == pilot["lender"].id
    assert len(service.list_notifications(pilot["waiting"])) == 1
    assert service.list_notifications(pilot["waiting"])[0]["kind"] == "waitlist"
    assert app.list_reader_waitlist(pilot["waiting"])[0].notified_at
    assert {"ship", "receive", "lend", "return", "confirm-return"} <= {
        row["action"] for row in service.audit(lender)
    }
    assert not service.workbench(pilot["outsider"])["counts"]["returned_to_partner"]
    assert not service.audit(pilot["outsider"])


def test_reminders_validate_dates_and_unpaid_late_fee_blocks_lending(pilot):
    app = pilot["app"]
    today = _today()
    service = CirculationService(app, today=lambda: today)
    lender = pilot["lending"]
    pickup = pilot["receiving"]
    request_id = approved(pilot)
    service.perform(lender, request_id, "ship", {"copy_id": pilot["copy"].id})
    service.perform(pickup, request_id, "receive", {})
    for invalid in ({"quantity": 0}, {"quantity": -1}, {"quantity": True}, {"date": "tomorrow"}):
        with pytest.raises(ValidationError):
            service.perform(pickup, request_id, "lend", invalid)
    borrowed = service.perform(pickup, request_id, "lend", {})
    assert borrowed["loan"]["due_on"] == (today + timedelta(days=14)).isoformat()
    with pytest.raises(ValidationError):
        service.perform(
            pickup, request_id, "return", {"date": (today - timedelta(days=1)).isoformat()}
        )

    today += timedelta(days=12)
    assert service.refresh_reminders(pilot["outsider"]) == 0
    assert service.refresh_reminders(pickup) == 1
    assert service.refresh_reminders(pickup) == 0
    today += timedelta(days=3)
    assert service.workbench(pickup)["overdue"] == [request_id]
    assert service.refresh_reminders(pickup) == 1
    assert {"due-soon", "overdue"} <= {
        row["kind"] for row in service.list_notifications(pilot["reader"])
    }
    returned = service.perform(pickup, request_id, "return", {})
    assert returned["loan"]["fine_cents"] == 50
    assert returned["loan"]["paid_at"] is None

    other_title = app.register_title(pilot["admin"], "数据库", "编者")
    other_copy = app.register_copy(pilot["admin"], other_title.id, pilot["lender"].id)
    next_id = approved(pilot, other_title)
    service.perform(lender, next_id, "ship", {"copy_id": other_copy.id})
    service.perform(pickup, next_id, "receive", {})
    with pytest.raises(Conflict, match="未结清"):
        service.perform(pickup, next_id, "lend", {})
    assert service.details(pickup, next_id)["loan"] is None
    service.perform(pickup, request_id, "settle-fine", {})
    assert service.details(pickup, request_id)["loan"]["paid_at"]
    assert service.perform(pickup, next_id, "lend", {})["request"]["status"] == "on_loan"


def test_cancel_incident_and_unclaimed_return(pilot):
    today = _today()
    service = CirculationService(pilot["app"], today=lambda: today)
    lender = pilot["lending"]
    pickup = pilot["receiving"]
    cancelled_id = approved(pilot)
    cancelled = service.perform(lender, cancelled_id, "cancel", {"reason": "测试书目取消"})
    assert cancelled["request"]["status"] == "cancelled"
    with pytest.raises(Conflict):
        service.perform(lender, cancelled_id, "ship", {"barcode": "BOOK-1"})

    request_id = approved(pilot)
    service.perform(lender, request_id, "ship", {"barcode": "BOOK-1"})
    with pytest.raises(Conflict):
        service.perform(lender, request_id, "cancel", {"reason": "测试取消"})
    reported = service.perform(lender, request_id, "incident", {"reason": "运输信息待核实"})
    incident = reported["incidents"][0]
    assert incident["closed_at"] is None
    assert service.details(pilot["reader"], request_id)["incidents"] == []
    with pytest.raises(Conflict, match="异常"):
        service.perform(pickup, request_id, "receive", {})
    resolved = service.perform(
        pickup, request_id, "resolve-incident", {"incident_id": incident["id"], "reason": "已核对"}
    )
    assert resolved["incidents"][0]["closed_at"]
    service.perform(pickup, request_id, "receive", {})
    with pytest.raises(Conflict, match="保留期"):
        service.perform(pickup, request_id, "return-unclaimed", {"reason": "未取书"})
    today += timedelta(days=8)
    assert service.workbench(pickup)["unclaimed"] == [request_id]
    assert service.refresh_reminders(pickup) == 1
    with pytest.raises(Conflict, match="保留期"):
        service.perform(pickup, request_id, "lend", {})
    pending = service.perform(pickup, request_id, "return-unclaimed", {"reason": "超期未取"})
    assert pending["request"]["status"] == "return_pending"
    assert pending["loan"] is None
    assert (
        service.perform(lender, request_id, "confirm-return", {})["request"]["status"]
        == "returned_to_partner"
    )


def test_two_concurrent_requests_cannot_ship_one_copy(pilot):
    service = CirculationService(pilot["app"])
    requests = [approved(pilot), approved(pilot)]

    def ship(request_id):
        try:
            service.perform(pilot["lending"], request_id, "ship", {"copy_id": pilot["copy"].id})
        except Conflict:
            return False
        return True

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(ship, requests))
    assert results.count(True) == 1
    assert results.count(False) == 1


def test_t10_same_request_concurrent_shipping_has_one_record(pilot):
    request_id = approved(pilot)
    clients = []
    for _ in range(2):
        app = ApplicationService(pilot["app"].db_path)
        clients.append((CirculationService(app), app.login("lending", "lending-password")))
    barrier = Barrier(2)

    def ship(client):
        service, session = client
        barrier.wait(timeout=10)
        try:
            service.perform(session, request_id, "ship", {"barcode": "BOOK-1", "tracking": "T10"})
        except Conflict:
            return "rejected"
        return "shipped"

    with ThreadPoolExecutor(max_workers=2) as executor:
        assert sorted(executor.map(ship, clients)) == ["rejected", "shipped"]
    with transaction(pilot["app"].db_path, write=False) as db:
        assert db.execute(
            "SELECT COUNT(*) FROM ill_shipments WHERE request_id = ?", (request_id,)
        ).fetchone()[0] == 1
        assert db.execute(
            "SELECT status FROM loan_requests WHERE id = ?", (request_id,)
        ).fetchone()[0] == "in_transit"
        assert db.execute(
            "SELECT COUNT(*) FROM circulation_audit WHERE request_id = ? AND action = 'ship'",
            (request_id,),
        ).fetchone()[0] == 1
        assert not get_copy(db, pilot["copy"].id).available


def test_t09_shipment_survives_reopening_and_can_be_received(pilot):
    request_id = approved(pilot)
    CirculationService(pilot["app"]).perform(
        pilot["lending"], request_id, "ship", {"barcode": "BOOK-1", "tracking": "REOPEN-1"}
    )
    reopened = ApplicationService(pilot["app"].db_path)
    staff = reopened.login("receiving", "receiving-password")
    service = CirculationService(reopened)
    details = service.details(staff, request_id)
    assert details["shipment"]["tracking"] == "REOPEN-1"
    assert details["shipment"]["copy_id"] == pilot["copy"].id
    assert details["shipment"]["received_at"] is None
    assert service.perform(staff, request_id, "receive", {})["request"]["status"] == "available_here"
    again = ApplicationService(pilot["app"].db_path)
    reader = again.login("reader", "reader-password")
    assert again.get_request_progress(reader, request_id).request.status == "available_here"
    assert len([
        n for n in CirculationService(again).list_notifications(reader) if n["kind"] == "arrived"
    ]) == 1


def test_repeated_receipt_preserves_first_receipt_and_one_notification(pilot):
    request_id = approved(pilot)
    service = CirculationService(pilot["app"])
    service.perform(pilot["lending"], request_id, "ship", {"barcode": "BOOK-1"})
    first = service.perform(pilot["receiving"], request_id, "receive", {})
    notices = service.list_notifications(pilot["reader"])
    with pytest.raises(Conflict):
        service.perform(pilot["receiving"], request_id, "receive", {})
    assert service.details(pilot["receiving"], request_id)["shipment"] == first["shipment"]
    assert service.list_notifications(pilot["reader"]) == notices
    assert len([n for n in notices if n["kind"] == "arrived"]) == 1


def test_failed_receipt_notification_rolls_back_all_changes(pilot, monkeypatch):
    import sqlite3

    import ill_hub.circulation as circulation_module

    request_id = approved(pilot)
    service = CirculationService(pilot["app"])
    service.perform(pilot["lending"], request_id, "ship", {"barcode": "BOOK-1"})

    def fail_notice(*args, **kwargs):
        raise sqlite3.OperationalError("simulated notification write failure")

    monkeypatch.setattr(circulation_module, "enqueue_notice", fail_notice)
    with pytest.raises(sqlite3.OperationalError):
        service.perform(pilot["receiving"], request_id, "receive", {})
    with transaction(pilot["app"].db_path, write=False) as db:
        assert db.execute(
            "SELECT status FROM loan_requests WHERE id = ?", (request_id,)
        ).fetchone()[0] == "in_transit"
        assert db.execute(
            "SELECT received_at FROM ill_shipments WHERE request_id = ?", (request_id,)
        ).fetchone()[0] is None
        assert get_copy(db, pilot["copy"].id).current_library_id is None
        assert db.execute(
            "SELECT COUNT(*) FROM circulation_audit WHERE request_id = ? AND action = 'receive'",
            (request_id,),
        ).fetchone()[0] == 0
        assert db.execute(
            "SELECT COUNT(*) FROM reader_notifications WHERE request_id = ? AND kind = 'arrived'",
            (request_id,),
        ).fetchone()[0] == 0


def test_t06_one_cent_unpaid_balance_blocks_loan_and_settlement_restores_it(pilot):
    app = pilot["app"]
    today = _today()
    service = CirculationService(app, today=lambda: today)
    first_id = approved(pilot)
    service.perform(pilot["lending"], first_id, "ship", {"barcode": "BOOK-1"})
    service.perform(pilot["receiving"], first_id, "receive", {})
    service.perform(pilot["receiving"], first_id, "lend", {})
    service.perform(pilot["receiving"], first_id, "return", {})
    with transaction(app.db_path) as db:
        # Boundary fixture: emulate an existing unsettled one-cent fee.
        db.execute("UPDATE local_loans SET fine_cents = 1 WHERE request_id = ?", (first_id,))
    extra = app.register_copy(pilot["admin"], pilot["title"].id, pilot["lender"].id)
    second_id = approved(pilot)
    service.perform(pilot["lending"], second_id, "ship", {"copy_id": extra.id})
    service.perform(pilot["receiving"], second_id, "receive", {})
    with pytest.raises(Conflict, match="未结清"):
        service.perform(pilot["receiving"], second_id, "lend", {})
    assert service.details(pilot["receiving"], second_id)["loan"] is None
    service.perform(pilot["receiving"], first_id, "settle-fine", {})
    assert service.perform(pilot["receiving"], second_id, "lend", {})["request"]["status"] == "on_loan"
