"""Every write to the database goes through here, after the API has validated it.

The AI cannot call any of these functions.
"""

from __future__ import annotations

import re
from collections import Counter
from datetime import date

from . import db
from .categories import (
    BANK_MOVING_MONEY,
    CATEGORIES,
    bank_category,
    clean_description,
    merchant_key,
    pretty_merchant,
    rule_category,
)
from .importer import ImportError_, parse_csv


# ------------------------------------------------------------------ goals and fund
def create_goal(
    name: str,
    target: float,
    deadline: str | None,
    saved: float = 0.0,
    why: str | None = None,
) -> str:
    gid = db.new_id()
    today = db.today().isoformat()
    db.x("UPDATE goals SET status='paused' WHERE status='active'")
    db.x(
        "INSERT INTO goals(id,name,target,deadline,why,created,status) VALUES(?,?,?,?,?,?, 'active')",
        (
            gid,
            name.strip()[:60],
            round(target, 2),
            deadline,
            (why or "").strip()[:140] or None,
            today + "T00:00:00",
        ),
    )
    if saved and saved > 0:
        db.x(
            "INSERT INTO fund(id,goal_id,amount,date,note,created) VALUES(?,?,?,?,?,?)",
            (db.new_id(), gid, round(saved, 2), today, "Starting amount", db.now()),
        )
    return gid


def update_goal(gid: str, **fields) -> None:
    allowed = {
        k: v
        for k, v in fields.items()
        if k in ("name", "target", "deadline", "why") and v is not ...
    }
    for k, v in allowed.items():
        db.x(f"UPDATE goals SET {k}=? WHERE id=?", (v, gid))


def finish_goal(gid: str) -> None:
    db.x(
        "UPDATE goals SET status='done', finished=? WHERE id=?",
        (db.today().isoformat(), gid),
    )


def move_fund(gid: str, amount: float, when: str, note: str | None = None) -> str:
    fid = db.new_id()
    db.x(
        "INSERT INTO fund(id,goal_id,amount,date,note,created) VALUES(?,?,?,?,?,?)",
        (fid, gid, round(amount, 2), when, (note or "").strip()[:80] or None, db.now()),
    )
    return fid


# ------------------------------------------------------------------ spending and income
def add_spending(items: list[dict]) -> list[str]:
    ids = []
    for it in items:
        sid = db.new_id()
        db.x(
            "INSERT INTO spending(id,date,amount,category,note,merchant,payment,source,created) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            (
                sid,
                it["date"],
                round(it["amount"], 2),
                it["category"],
                (it.get("note") or "").strip()[:60] or None,
                None,
                it.get("payment") or "account",
                "manual",
                db.now(),
            ),
        )
        ids.append(sid)
    return ids


def add_income(amount: float, when: str, note: str | None) -> str:
    iid = db.new_id()
    db.x(
        "INSERT INTO income(id,date,amount,note,source,created) VALUES(?,?,?,?,?,?)",
        (
            iid,
            when,
            round(amount, 2),
            (note or "").strip()[:60] or None,
            "manual",
            db.now(),
        ),
    )
    return iid


def delete(kind: str, eid: str) -> dict | None:
    table = {"spend": "spending", "income": "income", "fund": "fund"}[kind]
    row = db.one(f"SELECT * FROM {table} WHERE id=?", (eid,))
    if row:
        db.x(f"DELETE FROM {table} WHERE id=?", (eid,))
    return row


def restore(kind: str, row: dict) -> bool:
    """Put back a row that delete() returned (the Undo button). Only the table's real columns
    are accepted, and the row must be complete, so nothing else can be written this way.
    """
    table = {"spend": "spending", "income": "income", "fund": "fund"}[kind]
    with db.connect() as con:
        info = con.execute(f"PRAGMA table_info({table})").fetchall()
    allowed = {c["name"] for c in info}
    required = {c["name"] for c in info if c["notnull"] and c["dflt_value"] is None}
    if not row or not set(row) <= allowed or not required <= set(row):
        return False
    refund = (
        kind == "spend" and row.get("note") == "Refund" and row.get("source") == "csv"
    )
    if (
        not isinstance(row.get("amount"), (int, float))
        or row["amount"] == 0
        or (kind != "fund" and row["amount"] < 0 and not refund)
    ):
        return False
    cols = [c for c in row]
    db.x(
        f"INSERT OR REPLACE INTO {table}({','.join(cols)}) VALUES({','.join('?' * len(cols))})",
        tuple(row[c] for c in cols),
    )
    return True


# ------------------------------------------------------------------ CSV import
# Paying a credit card from a bank account. The purchases are already counted from the card,
# so this is money moving between your own accounts, not spending.
CARD_PAYMENT = re.compile(
    r"\b(PAYMENT|PAYMT|PMT|AUTOPAY|AUTO PAY|EPAY|E-PAY|BILL PAY)\b.*\b(CREDIT CARD|CARD|CRD|VISA|MASTERCARD|AMEX|"
    r"AMERICAN EXPRESS|DISCOVER|CAPITAL ONE|CHASE|CITI|BARCLAYCARD|SYNCHRONY)\b|"
    r"\b(CREDIT CARD|CARD|CRD|VISA|MASTERCARD|AMEX|AMERICAN EXPRESS|DISCOVER|CAPITAL ONE|CITI|BARCLAYCARD|SYNCHRONY)\b"
    r".*\b(PAYMENT|PAYMT|PMT|AUTOPAY|AUTO PAY|EPAY|E-PAY)\b|CREDIT CARD PMT|AMEX EPAYMENT|\bEPAY\b"
)
# The same payment as the card company writes it.
CARD_SIDE_PAYMENT = re.compile(
    r"PAYMENT\s*-?\s*THANK|THANK YOU|PAYMENT RECEIVED|ONLINE PAYMENT\b(?!\s*-)|AUTOPAY PAYMENT|AUTOMATIC PAYMENT|"
    r"MOBILE PAYMENT|ONLINE PMT|PAYMENT\s*-\s*(ONLINE|MOBILE|AUTO)|CREDIT BALANCE REFUND|^PAYMENT$|^PAYMENT\b.*\bRECEIVED"
)
# Moving money between your own accounts (checking, savings).
OWN_TRANSFER = re.compile(
    r"\b(TRANSFER|XFER|TRF|TRNSFR)\b.*\b(SAVINGS?|SAV|CHECKING|CHK|CHKG|ACCOUNT|ACCT|SHARE|BROKERAGE)\b|"
    r"\b(TO|FROM) (SAVINGS?|CHECKING)\b|ONLINE TRANSFER (TO|FROM)|INTERNAL TRANSFER|ONLINE BANKING TRANSFER"
)
REFUND = re.compile(
    r"REFUND|\bRETURN\b|RETURNED|REVERSAL|REVERSED|\bCREDIT ADJ|ADJUSTMENT CREDIT|CHARGEBACK|"
    r"PURCHASE CREDIT|MERCHANT CREDIT|\bRETURNS?\b"
)
INTEREST_EARNED = re.compile(
    r"INTEREST (CREDIT|PAID|EARNED|PAYMENT)|DIVIDEND|\bINT PD\b|APY EARNED"
)
MONEY_IN = re.compile(
    r"ZELLE.*FROM|VENMO.*(CASHOUT|CASH OUT|TRANSFER)|CASH APP|MOBILE DEPOSIT|ATM DEPOSIT|DEPOSIT|"
    r"\bACH CREDIT\b|DIRECT DEP|TAX REFUND|IRS TREAS|STATE REFUND"
)
CARD_NAME = re.compile(
    r"card|visa|amex|mastercard|discover|capital.?one|citi|chase.?freedom|sapphire",
    re.I,
)
BANK_NAME = re.compile(r"checking|savings|chk|bank|debit", re.I)


def classify_file(parsed: dict, filename: str) -> tuple[str, str]:
    """Is this a bank account or a credit card, and why we think so.

    The person never has to say. A card statement lists purchases and a 'Payment Thank You'
    when the bill is paid. A bank statement lists paychecks, rent, transfers and a balance.
    """
    txns, det = parsed["transactions"], parsed["detected"]
    card, bank = [], []
    types = Counter(t["type"] for t in txns if t["type"])
    if types["purchase"] or types["payment"]:
        card.append((3, "its Type column says Purchase and Payment"))
    side = sum(
        1 for t in txns if CARD_SIDE_PAYMENT.search(clean_description(t["description"]))
    )
    if side:
        card.append((3, "it has card payments like 'Payment Thank You'"))
    if any(
        re.search(
            r"INTEREST CHARGE|PURCHASE INTEREST|FINANCE CHARGE",
            t["description"].upper(),
        )
        for t in txns
    ):
        card.append((1, "it has an interest charge"))
    if det.get("category") and not det.get("balance"):
        card.append((1, "it has the bank's own categories"))
    if CARD_NAME.search(filename or ""):
        card.append((2, "the file name says card"))

    descs = [clean_description(t["description"]) for t in txns]
    if any(
        rule_category(d, 1) == "income"
        and re.search(r"PAYROLL|DIRECT DEP|DIR DEP|SALARY", d)
        for d in descs
    ):
        bank.append((3, "it has paychecks"))
    if det.get("balance"):
        bank.append((2, "it has a running balance"))
    if any(
        CARD_PAYMENT.search(d)
        or OWN_TRANSFER.search(d)
        or re.search(r"\bATM\b|\bRENT\b|CHECK ?#?\d", d)
        for d in descs
    ):
        bank.append((2, "it has transfers, card payments or rent going out"))
    if BANK_NAME.search(filename or "") and not CARD_NAME.search(filename or ""):
        bank.append((2, "the file name says bank account"))

    sc, sb = sum(s for s, _ in card), sum(s for s, _ in bank)
    if sc > sb:
        return "card", max(card, key=lambda s: s[0])[1]
    return "bank", (
        max(bank, key=lambda s: s[0])[1]
        if bank
        else "nothing in it looks like a credit card"
    )


def _card_purchase_sign(txns: list[dict]) -> int:
    """Cards disagree on signs: some list purchases as positive, some as negative. The card's
    payments are always the other sign, so they tell us which is which."""
    pay = [
        t["amount"]
        for t in txns
        if t["type"] == "payment"
        or CARD_SIDE_PAYMENT.search(clean_description(t["description"]))
    ]
    if pay:
        return -1 if sum(1 for a in pay if a > 0) >= len(pay) / 2 else 1
    buys = [t["amount"] for t in txns if t["type"] == "purchase"]
    pool = buys or [t["amount"] for t in txns]
    return 1 if sum(1 for a in pool if a > 0) > len(pool) / 2 else -1


def _spend_category(desc: str, bank_cat: str | None) -> str:
    """Our merchant rules first, then the bank's own label, then Other."""
    cat = rule_category(desc, -1.0)
    if cat in (None, "other", "income", "transfer"):
        cat = bank_category(bank_cat) or cat
    return cat if cat in CATEGORIES and cat not in ("income", "transfer") else "other"


def import_csv(raw: bytes, kind: str, filename: str) -> dict:
    """Read a bank or credit card CSV and add what is new. Returns what happened, in counts.

    kind is 'auto' (work it out), 'bank' or 'card'. Nothing is double counted:
    - Paying a card from the bank is a transfer. The card's own 'Payment Thank You' is left out.
    - Moving money between your own accounts is a transfer, not income or spending.
    - A refund or return takes money off spending in its category.
    - The exact same file twice adds nothing, and so does a row already imported from another
      file (same date, amount and merchant). Two identical rows in one file both count.
    - A row that matches a purchase typed by hand (same amount, within a day) is linked to it.
    """
    import hashlib
    import json

    fingerprint = hashlib.sha256(raw).hexdigest()
    seen_file = db.one(
        "SELECT filename, created FROM imports WHERE file_hash=?", (fingerprint,)
    )
    if seen_file:
        return {
            "duplicate_file": True,
            "same_as": seen_file["filename"],
            "added_on": seen_file["created"],
            "added": 0,
            "filename": filename,
        }

    parsed = parse_csv(raw, db.today())
    txns = parsed["transactions"]
    why = "you chose it"
    if kind not in ("bank", "card"):
        kind, why = classify_file(parsed, filename)
    imp = db.new_id()
    n = Counter()
    purchase_sign = _card_purchase_sign(txns) if kind == "card" else -1
    payment = "card" if kind == "card" else "account"

    seen = Counter()
    for t in txns:
        desc, amount, iso = t["description"], t["amount"], t["date"].isoformat()
        clean = clean_description(desc)
        key0 = f"{kind}|{iso}|{abs(amount):.2f}|{merchant_key(desc)}"
        seen[key0] += 1
        key = f"{key0}#{seen[key0]}"
        if db.one(
            "SELECT 1 FROM spending WHERE dedupe=? UNION SELECT 1 FROM income WHERE dedupe=?",
            (key, key),
        ):
            n["already_had"] += 1
            continue

        out = (amount < 0) if kind == "bank" else ((amount > 0) == (purchase_sign > 0))
        size = abs(amount)
        bank_says = (t["category"] or "").strip().lower()

        if kind == "card":
            if (
                t["type"] == "payment"
                or CARD_SIDE_PAYMENT.search(clean)
                or (not out and bank_says in BANK_MOVING_MONEY)
            ):
                n["card_payments"] += 1  # the bank side already shows this payment
                continue
            if out:
                if _link_manual(iso, size, desc, key, imp):
                    n["matched_manual"] += 1
                    continue
                _insert_spend(
                    iso,
                    size,
                    _spend_category(desc, t["category"]),
                    desc,
                    payment,
                    imp,
                    key,
                )
                n["spending"] += 1
            else:
                _insert_spend(
                    iso,
                    -size,
                    _spend_category(desc, t["category"]),
                    desc,
                    payment,
                    imp,
                    key,
                    note="Refund",
                )
                n["refunds"] += 1
            continue

        # bank account
        if not out:  # money in
            if OWN_TRANSFER.search(clean):
                n["transfers_in"] += 1  # your own money arriving from another account
            elif REFUND.search(clean) and rule_category(desc, 1) != "income":
                _insert_spend(
                    iso,
                    -size,
                    _spend_category(desc, t["category"]),
                    desc,
                    payment,
                    imp,
                    key,
                    note="Refund",
                )
                n["refunds"] += 1
            elif (
                rule_category(desc, amount) == "income"
                or INTEREST_EARNED.search(clean)
                or MONEY_IN.search(clean)
                or t["type"] == "credit"
                and size >= 100
            ):
                note = (
                    "Interest"
                    if INTEREST_EARNED.search(clean)
                    else pretty_merchant(desc)
                )
                db.x(
                    "INSERT INTO income(id,date,amount,note,source,import_id,dedupe,created) VALUES(?,?,?,?,?,?,?,?)",
                    (
                        db.new_id(),
                        iso,
                        round(size, 2),
                        note[:60],
                        "csv",
                        imp,
                        key,
                        db.now(),
                    ),
                )
                n["income"] += 1
            else:
                n["small_credits"] += 1  # a small credit we can't name
            continue
        if CARD_PAYMENT.search(clean):
            _insert_spend(
                iso,
                size,
                "transfer",
                desc,
                payment,
                imp,
                key,
                note="Credit card payment",
            )
            n["transfers"] += 1
            continue
        if OWN_TRANSFER.search(clean):
            to = "savings" if re.search(r"SAV", clean) else "another account"
            _insert_spend(
                iso, size, "transfer", desc, payment, imp, key, note=f"Transfer to {to}"
            )
            n["transfers"] += 1
            continue
        if _link_manual(iso, size, desc, key, imp):
            n["matched_manual"] += 1
            continue
        _insert_spend(
            iso, size, _spend_category(desc, t["category"]), desc, payment, imp, key
        )
        n["spending"] += 1

    det = parsed["detected"]
    added = n["spending"] + n["income"] + n["refunds"] + n["transfers"]
    left_out = n["card_payments"] + n["transfers_in"] + n["small_credits"]
    info = {
        "why": why,
        "columns": {
            k: det[k]
            for k in ("date", "description", "amount", "type", "category", "balance")
        },
        "problems": parsed["problems"],
        "counts": dict(n),
        "balance": parsed["balance"],
    }
    db.x(
        "INSERT INTO imports(id,filename,kind,rows,added,skipped,first_date,last_date,created,file_hash,info) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (
            imp,
            (filename or "upload.csv")[:80],
            kind,
            det["rows"],
            added,
            left_out + n["already_had"],
            det["first_date"],
            det["last_date"],
            db.now(),
            fingerprint,
            json.dumps(info),
        ),
    )
    return {
        "id": imp,
        "filename": filename,
        "kind": kind,
        "why": why,
        "rows": det["rows"],
        "added": added,
        "spending": n["spending"],
        "income": n["income"],
        "refunds": n["refunds"],
        "transfers": n["transfers"],
        "card_payments": n["card_payments"],
        "transfers_in": n["transfers_in"],
        "small_credits": n["small_credits"],
        "already_had": n["already_had"],
        "matched_manual": n["matched_manual"],
        "unreadable": det["skipped"],
        "problems": parsed["problems"],
        "skipped": left_out,  # kept for older callers: rows deliberately left out
        "first_date": det["first_date"],
        "last_date": det["last_date"],
        "columns": det,
        "duplicate_file": False,
    }


def remove_import(imp: str) -> dict | None:
    """Take back everything one uploaded file added. Purchases typed by hand that the file was
    linked to are kept, and just lose the bank's merchant name."""
    row = db.one("SELECT * FROM imports WHERE id=?", (imp,))
    if not row:
        return None
    spend = db.one(
        "SELECT COUNT(*) n FROM spending WHERE import_id=? AND source='csv'", (imp,)
    )["n"]
    inc = db.one("SELECT COUNT(*) n FROM income WHERE import_id=?", (imp,))["n"]
    db.x("DELETE FROM spending WHERE import_id=? AND source='csv'", (imp,))
    db.x("DELETE FROM income WHERE import_id=?", (imp,))
    db.x(
        "UPDATE spending SET merchant=NULL, source='manual', dedupe=NULL, import_id=NULL "
        "WHERE import_id=? AND source='manual+csv'",
        (imp,),
    )
    db.x("DELETE FROM imports WHERE id=?", (imp,))
    return {"filename": row["filename"], "removed": spend + inc}


def _insert_spend(iso, amount, cat, desc, payment, imp, key, note=None):
    db.x(
        "INSERT INTO spending(id,date,amount,category,note,merchant,payment,source,import_id,dedupe,created) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (
            db.new_id(),
            iso,
            round(amount, 2),
            cat if cat in CATEGORIES else "other",
            note,
            desc[:120],
            payment,
            "csv",
            imp,
            key,
            db.now(),
        ),
    )


def _link_manual(
    iso: str, amount: float, desc: str, key: str, imp: str | None = None
) -> bool:
    """If the user already typed this purchase by hand, attach the bank's merchant name to it."""
    d = date.fromisoformat(iso)
    row = db.one(
        "SELECT id FROM spending WHERE source='manual' AND merchant IS NULL AND ABS(amount-?)<0.005 "
        "AND date BETWEEN date(?, '-1 day') AND date(?, '+1 day') LIMIT 1",
        (amount, d.isoformat(), d.isoformat()),
    )
    if not row:
        return False
    db.x(
        "UPDATE spending SET merchant=?, source='manual+csv', dedupe=?, import_id=? WHERE id=?",
        (desc[:120], key, imp, row["id"]),
    )
    return True


__all__ = ["ImportError_"]
