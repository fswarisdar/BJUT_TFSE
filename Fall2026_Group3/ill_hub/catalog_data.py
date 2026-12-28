import csv
import sqlite3
from io import StringIO

from .errors import Conflict, ValidationError
from .models import BookTitle
from .validation import clean_text

TitleFields = tuple[str, str, str, str, int | None, str]
_CSV_COLUMNS = {"title", "author", "publisher", "isbn", "publication_year", "edition", "barcode"}


def title_fields(title, author, publisher, isbn, publication_year, edition) -> TitleFields:
    publisher = clean_text(publisher, "出版社", 160, allow_empty=True)
    edition = clean_text(edition, "版次", 80, allow_empty=True)
    isbn = clean_text(isbn, "ISBN", 32, allow_empty=True).replace("-", "").replace(" ", "").upper()
    if isbn and not _valid_isbn(isbn):
        raise ValidationError("ISBN 必须是校验位正确的 ISBN-10 或 ISBN-13。")
    if publication_year is not None and (
        type(publication_year) is not int or not 1 <= publication_year <= 9999
    ):
        raise ValidationError("出版年份必须是 1 至 9999 之间的整数。")
    return (
        clean_text(title, "题名", 250),
        clean_text(author, "作者", 150),
        publisher,
        isbn,
        publication_year,
        edition,
    )


def _valid_isbn(isbn: str) -> bool:
    if len(isbn) == 13 and isbn.startswith(("978", "979")) and isbn.isascii() and isbn.isdigit():
        return (
            sum(int(digit) * (1 if index % 2 == 0 else 3) for index, digit in enumerate(isbn)) % 10
            == 0
        )
    if (
        len(isbn) == 10
        and isbn.isascii()
        and isbn[:-1].isdigit()
        and (isbn[-1].isdigit() or isbn[-1] == "X")
    ):
        digits = [int(digit) for digit in isbn[:-1]] + [10 if isbn[-1] == "X" else int(isbn[-1])]
        return sum(digit * (10 - index) for index, digit in enumerate(digits)) % 11 == 0
    return False


def insert_title(db: sqlite3.Connection, fields: TitleFields) -> BookTitle:
    try:
        result = db.execute(
            """INSERT INTO book_titles (title, author, publisher, isbn, publication_year, edition)
               VALUES (?, ?, ?, ?, ?, ?)""",
            fields,
        )
    except sqlite3.IntegrityError as exc:
        raise Conflict("该 ISBN 已登记，请给原书目添加复本。") from exc
    return BookTitle(result.lastrowid, *fields)


def import_copies(db: sqlite3.Connection, library_id: int, csv_document: str) -> dict[str, int]:
    if not isinstance(csv_document, str) or not csv_document.strip() or len(csv_document) > 150_000:
        raise ValidationError("请提供有效的 CSV 数据，最多 150000 个字符。")
    reader = csv.DictReader(StringIO(csv_document.removeprefix("\ufeff"), newline=""), strict=True)
    titles_added = copies_added = 0
    try:
        columns = reader.fieldnames or []
        known_columns = set(columns)
        if (
            len(known_columns) != len(columns)
            or not {"title", "author", "barcode"} <= known_columns <= _CSV_COLUMNS
        ):
            raise ValidationError("CSV 表头须含 title、author、barcode，并使用模板字段。")
        for entry in reader:
            if copies_added >= 500:
                raise ValidationError("每次最多导入 500 册复本。")
            try:
                added = _import_copy(db, library_id, entry)
            except (Conflict, ValidationError) as exc:
                raise type(exc)(f"CSV 第 {reader.line_num} 行：{exc}") from exc
            titles_added += added
            copies_added += 1
    except csv.Error as exc:
        raise ValidationError(f"CSV 第 {reader.line_num} 行格式无效。") from exc
    if not copies_added:
        raise ValidationError("CSV 中没有复本数据。")
    return {"titles_added": titles_added, "copies_added": copies_added}


def _import_copy(db: sqlite3.Connection, library_id: int, entry: dict) -> bool:
    if None in entry or None in entry.values():
        raise ValidationError("本行列数与表头不符。")
    year = entry.get("publication_year", "").strip()
    try:
        publication_year = int(year) if year else None
    except ValueError as exc:
        raise ValidationError("出版年份必须是整数。") from exc
    barcode = clean_text(entry["barcode"], "图书条码", 80)
    fields = title_fields(
        entry["title"],
        entry["author"],
        entry.get("publisher", ""),
        entry.get("isbn", ""),
        publication_year,
        entry.get("edition", ""),
    )
    title, author, publisher, isbn, year, edition = fields
    if isbn:
        existing = db.execute(
            "SELECT id, title, author FROM book_titles WHERE isbn = ?", (isbn,)
        ).fetchone()
        if existing and (existing["title"].casefold(), existing["author"].casefold()) != (
            title.casefold(),
            author.casefold(),
        ):
            raise Conflict("该 ISBN 已用于不同书目，请核对题名和作者。")
    else:
        existing = db.execute(
            """SELECT id FROM book_titles WHERE title = ? AND author = ? AND publisher = ?
               AND isbn = '' AND publication_year IS ? AND edition = ? ORDER BY id LIMIT 1""",
            (title, author, publisher, year, edition),
        ).fetchone()
    title_id = existing["id"] if existing else insert_title(db, fields).id
    try:
        db.execute(
            """INSERT INTO book_copies (title_id, owner_library_id, current_library_id, available, barcode)
               VALUES (?, ?, ?, 1, ?)""",
            (title_id, library_id, library_id, barcode),
        )
    except sqlite3.IntegrityError as exc:
        raise Conflict("所属馆已有此条码的复本。") from exc
    return existing is None
