"""Reading and writing the question upload spreadsheet. No database or web code here."""
from io import BytesIO

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

COLUMNS = ["subject_code", "topic", "question", "option_a", "option_b", "option_c", "option_d", "correct", "explanation", "source", "usage_rights"]
REQUIRED = COLUMNS[:8]  # the rest may be blank in a draft, but are required to publish
MAX_ROWS = 1000


class SheetError(ValueError):
    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


def _text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()


def build_template(subjects: list[tuple[str, str]]) -> bytes:
    book = Workbook()
    sheet = book.active
    sheet.title = "Questions"
    sheet.append(COLUMNS)
    for index, name in enumerate(COLUMNS, start=1):
        cell = sheet.cell(1, index)
        cell.font = Font(name="Manrope", bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="4B267D")
        letter = get_column_letter(index)
        sheet.column_dimensions[letter].width = 45 if name in ("question", "explanation") else 18
        # Text format stops Excel turning answers such as 1/2 into dates.
        for row in range(2, MAX_ROWS + 2):
            sheet[f"{letter}{row}"].number_format = "@"
    sheet.freeze_panes = "A2"
    codes = book.create_sheet("Subject codes")
    codes.append(["code", "subject"])
    for code, name in subjects:
        codes.append([code, name])
    out = BytesIO()
    book.save(out)
    return out.getvalue()


def parse_sheet(data: bytes, subject_codes: set[str]) -> list[dict]:
    """Returns clean rows, or raises SheetError listing every problem found."""
    try:
        book = load_workbook(BytesIO(data), read_only=True, data_only=True)
        sheet = book["Questions"] if "Questions" in book.sheetnames else book.worksheets[0]
        rows = sheet.iter_rows(values_only=True)
        header = [_text(v).lower() for v in next(rows, [])]
    except Exception:
        raise SheetError(["This is not a readable .xlsx file"])

    missing = [c for c in COLUMNS if c not in header]
    if missing:
        raise SheetError([f"Missing columns: {', '.join(missing)}"])

    parsed, errors, seen = [], [], set()
    for number, values in enumerate(rows, start=2):
        row = {c: _text(values[header.index(c)] if header.index(c) < len(values) else None) for c in COLUMNS}
        if not any(row.values()):
            continue
        if len(parsed) + len(errors) >= MAX_ROWS:
            raise SheetError([f"Upload at most {MAX_ROWS} questions at a time"])
        row["subject_code"] = row["subject_code"].upper()
        row["correct"] = row["correct"].upper()
        problems = [f"{c} is blank" for c in REQUIRED if not row[c]]
        if row["subject_code"] and row["subject_code"] not in subject_codes:
            problems.append(f"unknown subject_code '{row['subject_code']}'")
        if row["correct"] and row["correct"] not in ("A", "B", "C", "D"):
            problems.append("correct must be A, B, C or D")
        options = [row[f"option_{x}"] for x in "abcd" if row[f"option_{x}"]]
        if len(set(options)) != len(options):
            problems.append("two options are the same")
        key = (row["subject_code"], row["question"], tuple(options))
        if key in seen:
            problems.append("repeats an earlier row")
        seen.add(key)
        if problems:
            errors.append(f"Row {number}: {', '.join(problems)}")
        else:
            parsed.append(row)

    if errors:
        raise SheetError(errors)
    if not parsed:
        raise SheetError(["The sheet has no questions"])
    return parsed
