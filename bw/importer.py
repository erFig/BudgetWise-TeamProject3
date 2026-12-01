"""Read any CSV of transactions: a bank's export, a card's export, or one a person made by hand.

Every bank names its columns differently (Chase: "Posting Date", Capital One: separate
"Debit" and "Credit" columns, Wells Fargo: no header at all, many banks: a few lines of
account details before the header). This module finds the date, description and amount
by their names, or by what is in them when the names don't help, and reads each row on
its own so one bad row never sinks the file.

It only READS. What each row means (spending, income, a card payment, a refund) is
decided in ledger.py, and nothing here touches the database.

Privacy (Chapter 8, "name the assets you protect"): long digit runs such as account or
card numbers are masked before anything is stored or shown to a model.
"""

from __future__ import annotations

import csv
import io
import sys
import math
import re
from collections import Counter
from datetime import date, datetime, timedelta

# Column names, best first. Matching is on the lower-cased header: exact names are tried
# before "contains", so "Transaction Date" wins over "Post Date" when a file has both.
DATE_NAMES = [
    "transaction date",
    "trans. date",
    "trans date",
    "txn date",
    "date",
    "posting date",
    "posted date",
    "post date",
    "posted",
    "value date",
    "booking date",
    "when",
    "day",
]
DESC_NAMES = [
    "description",
    "transaction description",
    "payee",
    "merchant",
    "merchant name",
    "name",
    "memo",
    "narrative",
    "particulars",
    "details",
    "item",
    "what",
    "store",
    "where",
    "notes",
    "note",
]
AMOUNT_NAMES = [
    "amount",
    "transaction amount",
    "amount (usd)",
    "amount usd",
    "amt",
    "value",
    "cost",
    "price",
    "spent",
    "total",
]
DEBIT_NAMES = [
    "debit",
    "debits",
    "withdrawal",
    "withdrawals",
    "debit amount",
    "money out",
    "paid out",
    "outflow",
    "out",
]
CREDIT_NAMES = [
    "credit",
    "credits",
    "deposit",
    "deposits",
    "credit amount",
    "money in",
    "paid in",
    "inflow",
    "in",
]
BALANCE_NAMES = [
    "balance",
    "running bal.",
    "running balance",
    "available balance",
    "ledger balance",
]
TYPE_NAMES = [
    "type",
    "transaction type",
    "trans type",
    "details",
    "debit/credit",
    "dr/cr",
    "cr/dr",
]
CATEGORY_NAMES = ["category", "categories", "bank category"]
EVERY_NAME = set(
    DATE_NAMES
    + DESC_NAMES
    + AMOUNT_NAMES
    + DEBIT_NAMES
    + CREDIT_NAMES
    + BALANCE_NAMES
    + TYPE_NAMES
    + CATEGORY_NAMES
) | {
    "reference",
    "reference number",
    "transaction id",
    "id",
    "check number",
    "check or slip #",
    "account",
}

MAX_ROWS = 5000
csv.field_size_limit(
    min(sys.maxsize, 2**31 - 1)
)  # one huge broken field shouldn't stop the read
MAX_AMOUNT = 10_000_000  # bigger than this is a column of IDs, not money
FUTURE_DAYS = 3  # a statement can be a day or two ahead of us, not more
SUMMARY_LINE = re.compile(
    r"^(TOTALS?\b|SUB-?TOTAL|BEGINNING BALANCE|ENDING BALANCE|OPENING BALANCE|"
    r"CLOSING BALANCE|BALANCE FORWARD|PREVIOUS BALANCE|NEW BALANCE)",
    re.I,
)


class ImportError_(ValueError):
    """A friendly message for the person uploading the file."""


# ------------------------------------------------------------------ one cell at a time
DATE_FORMATS = [
    "%Y-%m-%d",
    "%m/%d/%Y",
    "%m/%d/%y",
    "%m-%d-%Y",
    "%m-%d-%y",
    "%Y/%m/%d",
    "%Y%m%d",
    "%m.%d.%Y",
    "%b %d, %Y",
    "%b %d %Y",
    "%B %d, %Y",
    "%B %d %Y",
    "%d %b %Y",
    "%d-%b-%Y",
    "%d-%b-%y",
    "%d %B %Y",
    "%b. %d, %Y",
]
DAY_FIRST = ["%d/%m/%Y", "%d/%m/%y", "%d-%m-%Y", "%d-%m-%y", "%d.%m.%Y"]
NO_YEAR = ["%m/%d", "%m-%d", "%b %d", "%B %d", "%d %b", "%d %B"]
_TIME = re.compile(
    r"[ T]\d{1,2}:\d{2}(:\d{2})?(\.\d+)?\s*([AaPp][Mm])?(Z|[+-]\d{2}:?\d{2})?$"
)


def _parse_date(
    text: str, day_first: bool = False, today: date | None = None
) -> date | None:
    """A date in any common shape. A date with no year is put in the last 12 months."""
    text = _TIME.sub("", (text or "").strip().strip('"')).strip()
    if not text or len(text) > 30:
        return None
    for fmt in (DAY_FIRST + DATE_FORMATS) if day_first else (DATE_FORMATS + DAY_FIRST):
        try:
            d = datetime.strptime(text, fmt).date()
        except ValueError:
            continue
        return d if 1990 <= d.year <= 2100 else None
    today = today or date.today()
    for fmt in NO_YEAR:
        try:
            d = datetime.strptime(f"{text} {today.year}", f"{fmt} %Y").date()
        except ValueError:
            continue
        return (
            d.replace(year=d.year - 1) if d > today + timedelta(days=FUTURE_DAYS) else d
        )
    return None


def _looks_day_first(values: list[str]) -> bool:
    """True when a slash date column has a first part above 12 (25/11/2026), so it is day/month."""
    for v in values:
        m = re.match(r"^\s*(\d{1,2})[/.-](\d{1,2})[/.-]\d{2,4}", v or "")
        if m and int(m.group(1)) > 12 >= int(m.group(2)):
            return True
    return False


def _parse_amount(text: str) -> float | None:
    """Money in any common shape: $1,234.56  (12.34)  12.34-  -$12.34  12.34 CR  1.234,56  USD 5."""
    t = (text or "").strip().replace("−", "-").replace(" ", " ")
    if not t:
        return None
    sign = 1
    up = t.upper()
    if up.endswith("CR"):
        t = t[:-2]
    elif up.endswith("DR"):
        t, sign = t[:-2], -1
    t = re.sub(r"(?i)\b(USD|US\$|EUR|GBP|CAD)\b|[$€£¥]", "", t).strip()
    if t.startswith("(") and t.endswith(")"):
        t, sign = t[1:-1].strip(), -sign
    if t.endswith("-"):
        t, sign = t[:-1].strip(), -sign
    if t.startswith("-"):
        t, sign = t[1:].strip(), -sign
    elif t.startswith("+"):
        t = t[1:].strip()
    t = t.replace(" ", "").replace("'", "")
    if "," in t and "." in t:  # the last one is the decimal point
        t = (
            t.replace(".", "").replace(",", ".")
            if t.rfind(",") > t.rfind(".")
            else t.replace(",", "")
        )
    elif "," in t:
        t = (
            t.replace(",", "")
            if re.fullmatch(r"\d{1,3}(,\d{3})+", t)
            else t.replace(",", ".")
        )
    if not re.fullmatch(r"\d+(\.\d+)?|\.\d+", t):
        return None
    value = float(t)
    if math.isinf(value) or math.isnan(value) or value > MAX_AMOUNT:
        return None
    return round(sign * value, 2)


def _type_hint(text: str) -> str | None:
    """What a bank's own Type column says: purchase, payment, refund, debit or credit."""
    t = re.sub(r"[^A-Z ]", " ", (text or "").upper()).split()
    if not t:
        return None
    words = set(t)
    if words & {"PURCHASE", "PURCHASES", "SALE", "SALES"}:
        return "purchase"
    if words & {"REFUND", "RETURN", "RETURNS", "REVERSAL"}:
        return "refund"
    if t[0] in ("PAYMENT", "PAYMENTS") or words == {"PAYMENT", "RECEIVED"}:
        return "payment"
    if t[0] in ("DEBIT", "DR", "WITHDRAWAL") or words & {"WITHDRAWAL"}:
        return "debit"
    if t[0] in ("CREDIT", "CR", "DEPOSIT") or words & {"DEPOSIT"}:
        return "credit"
    return None


def mask_numbers(text: str) -> str:
    """Hide account/card/reference numbers (6+ digits) but keep store numbers readable."""
    return re.sub(r"\d{6,}", lambda m: "••" + m.group()[-2:], str(text)).strip()


# ------------------------------------------------------------------ the file as a whole
def _decode(raw: bytes) -> str:
    """Bytes to text, or a plain message saying what the file really is."""
    if not raw or not raw.strip():
        raise ImportError_(
            "That file is empty. Download your transactions as a CSV and try again."
        )
    head = raw[:8]
    if head.startswith(b"PK"):
        raise ImportError_(
            "That's an Excel or zip file, not a CSV. In Excel, choose File, Save As, "
            "and pick CSV, then upload that file."
        )
    if head.startswith(b"%PDF"):
        raise ImportError_(
            "That's a PDF statement. BudgetWise needs the CSV version: on your bank's "
            "website, look for Download or Export, and choose CSV."
        )
    if head.startswith(b"\xd0\xcf\x11\xe0"):
        raise ImportError_(
            "That's an old Excel file (.xls). In Excel, choose File, Save As, and pick "
            "CSV, then upload that file."
        )
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        text = raw.decode("utf-16")
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1252", errors="replace")
    if "\x00" in text or sum(1 for c in text[:2000] if ord(c) < 9) > 2:
        raise ImportError_(
            "That doesn't look like a CSV file. Download your transactions as CSV and try again."
        )
    if re.match(r"\s*<(!doctype|html|\?xml)", text[:200], re.I):
        raise ImportError_(
            "That's a web page or XML file, not a CSV. On your bank's website, look for "
            "Download or Export, and choose CSV."
        )
    return text


def _rows(text: str) -> tuple[list[list[str]], str]:
    """Split into rows with whichever delimiter gives the most consistent columns."""
    # Old Macs end lines with a lone \r, and a damaged file can have one mid-line.
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [l for l in text.splitlines() if l.strip()][:40]
    best, best_score = ",", -1.0
    for d in (",", ";", "\t", "|"):
        counts = [len(r) for r in csv.reader(lines, delimiter=d)]
        if not counts:
            continue
        common, n = Counter(counts).most_common(1)[0]
        score = (n / len(counts)) * (common if common > 1 else 0)
        if score > best_score:
            best, best_score = d, score

    def by_line():
        # One line at a time, so a stray quote can only spoil its own line.
        out = []
        for line in text.split("\n"):
            try:
                out.append(
                    [c.strip() for c in next(csv.reader([line], delimiter=best), [])]
                )
            except csv.Error:
                out.append([c.strip().strip('"') for c in line.split(best)])
        return out

    try:
        rows = [
            [c.strip() for c in r]
            for r in csv.reader(io.StringIO(text), delimiter=best)
        ]
        real_lines = sum(1 for l in text.split("\n") if l.strip())
        if real_lines > 3 and len([r for r in rows if any(r)]) < real_lines * 0.6:
            rows = by_line()  # an unclosed quote swallowed the lines after it
    except csv.Error:
        rows = by_line()
    return [r for r in rows if any(c for c in r)], best


def _norm(h: str) -> str:
    return re.sub(r"\s+", " ", (h or "").strip().strip('"').lower())


def _find(
    headers: list[str], names: list[str], taken: set[int] = frozenset()
) -> int | None:
    lowered = [_norm(h) for h in headers]
    for name in names:  # exact names first, in priority order
        for i, h in enumerate(lowered):
            if h == name and i not in taken:
                return i
    for name in names:
        if len(name) < 4:  # "in", "out", "amt": too short to match inside a word
            continue
        for i, h in enumerate(lowered):
            if name in h and i not in taken:
                return i
    return None


def _header_row(rows: list[list[str]]) -> int | None:
    """Where the header is. Banks often put account details on the first few lines."""
    for i, r in enumerate(rows[:20]):
        cells = [_norm(c) for c in r if c.strip()]
        known = sum(
            1
            for c in cells
            if c in EVERY_NAME or any(n in c for n in ("date", "amount", "description"))
        )
        if (
            known >= 2
            and not any(_parse_date(c) for c in r)
            and sum(1 for c in r if _parse_amount(c) is not None) <= 1
        ):
            return i
    return None


def _guess_columns(body: list[list[str]], today: date) -> dict:
    """No header: decide by what the columns hold. Dates, then money, then the wordiest text."""
    sample = body[:30]
    ncol = max(len(r) for r in sample)

    def share(i, fn):
        vals = [r[i] for r in sample if i < len(r) and r[i].strip()]
        return sum(1 for v in vals if fn(v)) / len(vals) if vals else 0.0

    i_date = next(
        (
            i
            for i in range(ncol)
            if share(i, lambda v: _parse_date(v, today=today) is not None) > 0.8
        ),
        None,
    )
    numeric = [
        i
        for i in range(ncol)
        if i != i_date and share(i, lambda v: _parse_amount(v) is not None) > 0.8
    ]
    texty = [
        i
        for i in range(ncol)
        if i not in (i_date, *numeric)
        and share(i, lambda v: bool(re.search(r"[A-Za-z]{2}", v))) > 0.5
    ]
    i_desc = (
        max(texty, key=lambda i: len({r[i] for r in sample if i < len(r)}))
        if texty
        else None
    )
    # Two money columns side by side are usually amount then running balance.
    return {
        "date": i_date,
        "desc": i_desc,
        "amount": numeric[0] if numeric else None,
        "debit": None,
        "credit": None,
        "balance": numeric[1] if len(numeric) > 1 else None,
        "type": None,
        "category": None,
    }


def _find_columns(headers: list[str], body: list[list[str]]) -> dict:
    taken: set[int] = set()

    def pick(names):
        i = _find(headers, names, taken)
        if i is not None:
            taken.add(i)
        return i

    cols = {"date": pick(DATE_NAMES)}
    # A "Details" or "Type" column full of DEBIT / CREDIT is a type column, not the description.
    cols["type"] = None
    for i, h in enumerate(headers):
        if i in taken or _norm(h) not in TYPE_NAMES:
            continue
        vals = [r[i] for r in body[:50] if i < len(r) and r[i].strip()]
        if (
            vals
            and len({v.upper() for v in vals}) <= 8
            and sum(1 for v in vals if _type_hint(v)) / len(vals) > 0.6
        ):
            cols["type"] = i
            taken.add(i)
            break
    cols["amount"] = pick(AMOUNT_NAMES)
    cols["debit"] = cols["credit"] = None
    if cols["amount"] is None:
        cols["debit"], cols["credit"] = pick(DEBIT_NAMES), pick(CREDIT_NAMES)
    cols["balance"] = pick(BALANCE_NAMES)
    cols["category"] = pick(CATEGORY_NAMES)
    cols["desc"] = pick(DESC_NAMES)
    if cols["desc"] is None:  # the wordiest column nobody claimed
        free = [i for i in range(len(headers)) if i not in taken]
        wordy = [
            i
            for i in free
            if sum(
                1 for r in body[:30] if i < len(r) and re.search(r"[A-Za-z]{3}", r[i])
            )
            > 0
        ]
        cols["desc"] = (
            max(wordy, key=lambda i: len({r[i] for r in body[:30] if i < len(r)}))
            if wordy
            else None
        )
    return cols


def parse_csv(raw: bytes, today: date | None = None) -> dict:
    """Return {"transactions": [...], "balance": float|None, "detected": {...}, "problems": {...}}.

    Each transaction is {"date", "description", "amount", "row", "type", "category"}, with the
    amount signed as in the file once both columns are combined: money out is negative unless
    the file only uses positive numbers (ledger.py works the signs out from there).
    """
    today = today or date.today()
    text = _decode(raw)
    rows, delim = _rows(text)
    if len(rows) < 2 and not (rows and _parse_date(rows[0][0], today=today)):
        raise ImportError_(
            "That file has no transactions in it. Export at least a month of transactions "
            "as CSV and try again."
        )

    h = _header_row(rows)
    if h is not None:
        headers, body = rows[h], rows[h + 1 :]
        cols = _find_columns(headers, body)
        if cols["date"] is None or (
            cols["amount"] is None and cols["debit"] is None and cols["credit"] is None
        ):
            guessed = _guess_columns(body, today) if body else {}
            for k in ("date", "amount"):
                if cols.get(k) is None and guessed.get(k) is not None:
                    cols[k] = guessed[k]
    else:
        width = max(len(r) for r in rows[:30])
        headers, body = [f"column {i + 1}" for i in range(width)], rows
        cols = _guess_columns(body, today)

    if not body:
        raise ImportError_("That file has column names but no transactions under them.")
    missing = [
        w
        for w, ok in (
            ("dates", cols["date"] is not None),
            (
                "amounts",
                cols["amount"] is not None
                or cols["debit"] is not None
                or cols["credit"] is not None,
            ),
            ("descriptions", cols["desc"] is not None),
        )
        if not ok
    ]
    if missing:
        first = (
            headers if h is not None else rows[0]
        )  # no header found: show the top line instead
        shown = ", ".join(c for c in first[:8] if c.strip()) or "none"
        raise ImportError_(
            f"Couldn't find the {' and '.join(missing)} in that file, so it doesn't look like a "
            f"list of transactions. Its columns are: {shown}. A statement needs a date, a "
            "description and an amount for each row."
        )

    date_vals = [r[cols["date"]] for r in body if cols["date"] < len(r)]
    day_first = _looks_day_first(date_vals)

    def cell(r, k):
        i = cols.get(k)
        return r[i] if i is not None and i < len(r) else ""

    out, problems, balance_cells = [], Counter(), []
    for n, r in enumerate(body[:MAX_ROWS]):
        desc_raw = cell(r, "desc")
        if SUMMARY_LINE.match(desc_raw.strip()) or (
            not desc_raw and SUMMARY_LINE.match(" ".join(r).strip())
        ):
            problems["summary lines (totals or balances)"] += 1
            continue
        d = _parse_date(cell(r, "date"), day_first, today)
        if cols["amount"] is not None:
            amt = _parse_amount(cell(r, "amount"))
        else:
            debit, credit = _parse_amount(cell(r, "debit")), _parse_amount(
                cell(r, "credit")
            )
            amt = (
                None
                if debit is None and credit is None
                else round((credit or 0.0) - abs(debit or 0.0), 2)
            )
        desc = mask_numbers(desc_raw)
        if d is None:
            problems["rows without a date we could read"] += 1
            continue
        if amt is None:
            problems["rows without an amount we could read"] += 1
            continue
        if not desc:
            problems["rows without a description"] += 1
            continue
        if amt == 0:
            problems["rows of $0.00"] += 1
            continue
        if d > today + timedelta(days=FUTURE_DAYS):
            problems["rows dated in the future"] += 1
            continue
        out.append(
            {
                "date": d,
                "description": desc[:120],
                "amount": amt,
                "row": n,
                "type": _type_hint(cell(r, "type")),
                "category": cell(r, "category").strip() or None,
            }
        )
        if cols["balance"] is not None:
            balance_cells.append(cell(r, "balance"))
    if len(body) > MAX_ROWS:
        problems[f"rows after the first {MAX_ROWS}"] += len(body) - MAX_ROWS
    if not out:
        reasons = "; ".join(f"{n} {why}" for why, n in problems.most_common(3))
        raise ImportError_(
            "No transactions could be read from that file"
            + (f" ({reasons})." if reasons else ".")
        )

    # No minus signs anywhere: work the direction out from the Type column, or treat it as spending.
    if cols["amount"] is not None and all(t["amount"] > 0 for t in out):
        if any(t["type"] for t in out):
            for t in out:
                if t["type"] in ("purchase", "debit"):
                    t["amount"] = -t["amount"]
        else:
            from .categories import rule_category

            for t in out:
                if rule_category(t["description"], t["amount"]) != "income":
                    t["amount"] = -t["amount"]

    # The balance after the newest row: first row if newest-first, else last row.
    balance = None
    if balance_cells:
        newest_first = out[0]["date"] >= out[-1]["date"]
        balance = _parse_amount(balance_cells[0] if newest_first else balance_cells[-1])

    dates = [t["date"] for t in out]

    def name(i):
        return headers[i] if i is not None and i < len(headers) else None

    return {
        "transactions": out,
        "balance": balance,
        "problems": dict(problems),
        "headers": [h for h in headers if h.strip()],
        "detected": {
            "has_header": h is not None,
            "header_row": h,
            "delimiter": {",": "comma", ";": "semicolon", "\t": "tab", "|": "bar"}[
                delim
            ],
            "date": name(cols["date"]),
            "day_first": day_first,
            "description": name(cols["desc"]),
            "amount": name(cols["amount"])
            or " / ".join(x for x in (name(cols["debit"]), name(cols["credit"])) if x),
            "balance": name(cols["balance"]),
            "type": name(cols["type"]),
            "category": name(cols["category"]),
            "rows": len(out),
            "skipped": sum(problems.values()),
            "first_date": min(dates).isoformat(),
            "last_date": max(dates).isoformat(),
        },
    }
