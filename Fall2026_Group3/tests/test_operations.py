import os
from pathlib import Path

import pytest

from ill_hub import ApplicationService, Conflict
from ill_hub.operations import backup_database


def test_snapshot_can_be_restored_without_overwriting_an_existing_file(tmp_path: Path):
    source = tmp_path / "live.sqlite3"
    snapshot = tmp_path / "snapshot.sqlite3"
    restored = tmp_path / "restored.sqlite3"
    app = ApplicationService(source)
    app.create_initial_librarian("staff", "staff-password")
    librarian = app.login("staff", "staff-password")
    partner = app.register_library(librarian, "合作馆")
    backup_database(source, snapshot)

    app.register_library(librarian, "取书馆")
    with pytest.raises(Conflict):
        backup_database(source, snapshot)

    backup_database(snapshot, restored)
    restored_app = ApplicationService(restored)
    session = restored_app.login("staff", "staff-password")
    assert restored_app.list_libraries(session) == (partner,)
    # Windows stat mode does not express NTFS ACL permissions. Keep the backup,
    # no-overwrite and restore assertions above on every platform.
    if os.name == "posix":
        assert restored.stat().st_mode & 0o077 == 0
