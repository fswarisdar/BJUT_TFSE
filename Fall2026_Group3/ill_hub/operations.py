"""SQLite backup, integrity checking, and scheduled reminder commands."""

import argparse
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from .application import ApplicationService
from .circulation import CirculationService
from .errors import ApplicationError, Conflict, ValidationError


def _read_only(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)


def _check(db: sqlite3.Connection) -> None:
    if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
        raise ValidationError("SQLite 完整性检查失败。")
    if db.execute("PRAGMA foreign_key_check").fetchone() is not None:
        raise ValidationError("SQLite 外键检查失败。")


def backup_database(source: Path, destination: Path) -> Path:
    """Create a new consistent snapshot; POSIX mode 0600, Windows ACLs are inherited."""
    destination = destination.resolve()
    if destination.exists():
        raise Conflict("目标文件已存在，请指定新文件。")
    with TemporaryDirectory(prefix=".ill-backup-", dir=destination.parent) as directory:
        snapshot = Path(directory) / "snapshot.sqlite3"
        snapshot.touch(mode=0o600)
        with closing(_read_only(source)) as src, closing(sqlite3.connect(snapshot)) as target:
            src.backup(target)
            _check(target)
        try:
            os.link(snapshot, destination)
        except FileExistsError as exc:
            raise Conflict("目标文件已存在，请指定新文件。") from exc
    return destination


def main() -> int:
    parser = argparse.ArgumentParser(description="馆际互借系统运维命令")
    parser.add_argument("--db", type=Path, required=True, help="源数据库路径")
    commands = parser.add_subparsers(dest="command", required=True)
    backup = commands.add_parser("backup", help="保存到一个新 SQLite 文件")
    backup.add_argument("destination", type=Path)
    commands.add_parser("check", help="检查数据库完整性和外键")
    commands.add_parser("remind", help="生成待取书和应还日期提醒")
    args = parser.parse_args()
    try:
        if args.command == "backup":
            path = backup_database(args.db, args.destination)
            print(f"备份通过完整性检查，已保存到 {path}")
        elif args.command == "check":
            with closing(_read_only(args.db)) as db:
                _check(db)
            print("数据库完整性和外键检查通过。")
        else:
            with closing(_read_only(args.db)):
                pass
            created = CirculationService(ApplicationService(args.db)).refresh_reminders()
            print(f"已生成 {created} 条站内通知。")
    except (ApplicationError, OSError, sqlite3.Error) as exc:
        parser.exit(1, f"操作失败。{exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
