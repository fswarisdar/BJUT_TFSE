import hashlib
import sqlite3

import pytest

from ill_hub import ApplicationService, Conflict
from ill_hub.circulation import CirculationService
from ill_hub.demo import DEMO_ACCOUNTS, create_demo
from ill_hub.operations import backup_database


def test_demo_is_reproducible_from_source_and_never_overwrites(tmp_path):
    path = tmp_path / "demo.sqlite3"
    summary = create_demo(path)
    app = ApplicationService(path)
    for username, password in DEMO_ACCOUNTS.items():
        assert app.login(username, password).username == username
    reader = app.login("reader", DEMO_ACCOUNTS["reader"])
    assert app.get_request_progress(reader, summary["request_id"]).request.status == "approved"
    with sqlite3.connect(path) as db:
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 5
        assert db.execute("SELECT COUNT(*) FROM ill_shipments").fetchone()[0] == 0
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    with pytest.raises(Conflict):
        create_demo(path)
    assert hashlib.sha256(path.read_bytes()).hexdigest() == before
    service = CirculationService(app)
    lender = app.login("lender_demo", DEMO_ACCOUNTS["lender_demo"])
    assert service.perform(lender, summary["request_id"], "ship", {"barcode": "ILL-B-001"})[
        "request"
    ]["status"] == "in_transit"
    # Backup interoperability remains usable for the generated demo.
    backup_database(path, tmp_path / "snapshot.sqlite3")
