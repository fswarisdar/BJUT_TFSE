"""Create a fresh, disposable demonstration database without overwriting files."""

import argparse
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory

from .application import ApplicationService
from .errors import ApplicationError, Conflict
from .operations import backup_database

# These public credentials are for the synthetic course demonstration only.
DEMO_ACCOUNTS = {
    "librarian": "StaffDemo2026",
    "lender_demo": "LenderDemo2026",
    "pickup_demo": "PickupDemo2026",
    "reader": "ReaderDemo2026",
    "waitlist_demo": "WaitlistDemo2026",
}


def create_demo(destination: str | Path) -> dict[str, int]:
    destination = Path(destination).resolve()
    if destination.exists():
        raise Conflict("目标文件已存在。请指定新的演示数据库文件，不会覆盖现有数据。")
    if not destination.parent.is_dir():
        raise ValueError("数据库父目录不存在，请先创建目录。")
    with TemporaryDirectory(prefix=".ill-demo-", dir=destination.parent) as directory:
        source = Path(directory) / "seed.sqlite3"
        app = ApplicationService(source)
        app.create_initial_librarian("librarian", DEMO_ACCOUNTS["librarian"])
        admin = app.login("librarian", DEMO_ACCOUNTS["librarian"])
        lender = app.register_library(admin, "合作馆")
        pickup = app.register_library(admin, "取书馆")
        app.register_librarian(admin, "lender_demo", DEMO_ACCOUNTS["lender_demo"], lender.id)
        app.register_librarian(admin, "pickup_demo", DEMO_ACCOUNTS["pickup_demo"], pickup.id)
        app.register_reader(admin, "reader", DEMO_ACCOUNTS["reader"])
        app.register_reader(admin, "waitlist_demo", DEMO_ACCOUNTS["waitlist_demo"])
        title = app.register_title(admin, "软件工程（演示）", "演示作者", "课程演示出版社")
        app.register_copy(admin, title.id, lender.id, barcode="ILL-B-001")
        app.register_copy(admin, title.id, pickup.id, barcode="LOCAL-001")
        unavailable = app.register_title(admin, "软件测试（演示）", "演示作者")
        app.register_copy(admin, unavailable.id, lender.id, available=False, barcode="WAIT-001")
        reader = app.login("reader", DEMO_ACCOUNTS["reader"])
        request = app.submit_request(reader, title.id, lender.id, pickup.id)
        staff = app.login("lender_demo", DEMO_ACCOUNTS["lender_demo"])
        app.review_request(staff, request.id, approve=True)
        backup_database(source, destination)
    return {"request_id": request.id, "lender_id": lender.id, "pickup_id": pickup.id}


def main() -> int:
    parser = argparse.ArgumentParser(description="生成全新的馆际互借课程演示库")
    parser.add_argument("--db", type=Path, required=True, help="尚不存在的数据库文件路径")
    args = parser.parse_args()
    try:
        values = create_demo(args.db)
    except (ApplicationError, OSError, ValueError, sqlite3.Error) as error:
        parser.exit(1, f"生成失败。{error}\n")
    print(f"演示库已生成：{args.db.resolve()}")
    print(f"申请 #{values['request_id']} 已批准，待发运；条码 ILL-B-001。")
    print("演示账号和密码见 README.md。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
