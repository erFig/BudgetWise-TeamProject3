"""CSV import: any file in, the right numbers out, nothing counted twice.

The four files in tests/fixtures are the ones used in testing on 30 Nov 2026: a checking
account, a savings account, and two credit cards that use opposite signs. The November
numbers below were worked out by hand, row by row, from those files.
"""

from datetime import date
from pathlib import Path

import pytest

from bw import db, engine, ledger
from bw.importer import ImportError_, _parse_amount, _parse_date, parse_csv

S = Path(__file__).resolve().parent.parent / "samples"
F = Path(__file__).resolve().parent / "fixtures"
TODAY = date(2026, 11, 30)
FILES = [
    "04_credit_card_charges_negative.csv",
    "03_credit_card_charges_positive.csv",
    "02_savings_debit_credit.csv",
    "01_checking_signed.csv",
]


@pytest.fixture(autouse=True)
def pinned_today(monkeypatch):
    monkeypatch.setenv("BUDGETWISE_TODAY", TODAY.isoformat())


def _imp(name_or_bytes, kind="auto", filename=None):
    raw = (
        name_or_bytes
        if isinstance(name_or_bytes, bytes)
        else (F / name_or_bytes).read_bytes()
    )
    return ledger.import_csv(
        raw,
        kind,
        filename or (name_or_bytes if isinstance(name_or_bytes, str) else "f.csv"),
    )


def _all_four():
    return {f: _imp(f) for f in FILES}


# ------------------------------------------------------------------ the four test files
def test_each_file_is_read_as_the_right_kind():
    r = _all_four()
    assert [r[f]["kind"] for f in FILES] == ["card", "card", "bank", "bank"]


def test_every_row_lands_somewhere():
    r = _all_four()
    for f in FILES:
        x = r[f]
        placed = (
            x["spending"]
            + x["income"]
            + x["refunds"]
            + x["transfers"]
            + x["card_payments"]
            + x["transfers_in"]
            + x["small_credits"]
            + x["matched_manual"]
        )
        assert placed == x["rows"], f


def test_green_card_negative_purchases():
    x = _imp(FILES[0])
    assert (x["spending"], x["refunds"], x["card_payments"]) == (25, 2, 3)


def test_blue_card_positive_purchases():
    x = _imp(FILES[1])
    assert (x["spending"], x["refunds"], x["card_payments"]) == (64, 1, 6)
    # the interest charge is a cost, filed under bank fees
    assert (
        db.one("SELECT category FROM spending WHERE merchant='INTEREST CHARGE'")[
            "category"
        ]
        == "fees"
    )


def test_savings_transfers_are_not_income():
    x = _imp(FILES[2])
    assert (x["income"], x["transfers"], x["transfers_in"]) == (
        3,
        1,
        3,
    )  # 3 interest credits
    assert db.one("SELECT SUM(amount) s FROM income")["s"] == pytest.approx(
        6.79 + 7.90 + 7.18
    )


def test_checking_card_payments_and_transfers_are_not_spending():
    x = _imp(FILES[3])
    assert (
        x["spending"],
        x["income"],
        x["refunds"],
        x["transfers"],
        x["transfers_in"],
    ) == (34, 7, 1, 12, 1)
    notes = {
        r["note"] for r in db.q("SELECT note FROM spending WHERE category='transfer'")
    }
    assert notes == {"Credit card payment", "Transfer to savings"}


def test_november_matches_the_hand_count():
    _all_four()
    nov = engine.month_summary("2026-11", TODAY)
    # checking 2,062.36 (after the $12 fee came back) + green card 317.93 (after the $89.99
    # return) + blue card 1,245.34 (including the $18.50 interest charge)
    assert nov["total"] == 3625.63
    assert nov["count"] == 45
    assert nov["refunds"] == {"total": 101.99, "count": 2}
    assert nov["money_in"]["total"] == 4907.18  # 2 paychecks + $7.18 interest
    assert nov["card_payments"] == 1450.00  # 650 + 450 blue, 350 green
    assert nov["transfers_out"] == 400.00
    cats = {c["id"]: c["amount"] for c in nov["categories"]}
    assert cats["housing"] == 1450.00
    assert cats["travel"] == 228.50
    assert cats["fees"] == 18.50  # 12 fee - 12 reversal + 18.50 interest
    assert cats["shopping"] == 261.86  # the Best Buy return cancels its purchase
    assert cats["utilities"] == 224.36  # electric + internet + wireless
    assert cats["other"] == 80.00  # only the ATM withdrawal
    assert "transfer" not in cats and "income" not in cats


def test_card_payments_never_show_as_the_biggest_purchase():
    _all_four()
    big = engine.month_summary("2026-11", TODAY)["biggest"]
    assert big["amount"] == 228.50 and "Airline" in big["title"]


def test_two_identical_rows_in_one_file_both_count():
    _imp(FILES[1])
    assert (
        db.one("SELECT COUNT(*) n FROM spending WHERE merchant='PARKING METER'")["n"]
        == 2
    )


# ------------------------------------------------------------------ the same thing twice
def test_the_same_file_twice_adds_nothing():
    _imp(FILES[3])
    again = _imp(FILES[3], filename="copy of checking.csv")
    assert again["duplicate_file"] and again["added"] == 0
    assert again["same_as"] == FILES[3]


def test_an_overlapping_export_adds_only_the_new_rows():
    lines = (F / FILES[3]).read_text().splitlines()
    first = "\n".join(lines[:30]).encode()  # header + 29 rows
    _imp(first, filename="part1.csv")
    r = _imp((F / FILES[3]).read_bytes(), filename="all.csv")
    assert r["already_had"] > 0
    assert (
        db.one("SELECT COUNT(*) n FROM spending WHERE merchant LIKE 'OAKVIEW%'")["n"]
        == 3
    )


def test_removing_a_file_takes_back_everything_it_added():
    ledger.add_spending(
        [
            {
                "amount": 61.35,
                "category": "shopping",
                "note": "Walmart",
                "date": "2026-11-09",
            }
        ]
    )
    r = _imp(FILES[3])
    assert r["matched_manual"] == 1
    out = ledger.remove_import(r["id"])
    assert out["filename"] == FILES[3]
    assert db.one("SELECT COUNT(*) n FROM income")["n"] == 0
    left = db.q("SELECT * FROM spending")
    assert (
        len(left) == 1 and left[0]["source"] == "manual" and left[0]["merchant"] is None
    )
    assert not db.one("SELECT 1 FROM imports")
    assert _imp(FILES[3])["added"] > 0  # and it can be added again


# ------------------------------------------------------------------ the older samples
def test_chase_style_bank_sample():
    r = _imp((S / "sample_bank_checking.csv").read_bytes(), filename="bank.csv")
    assert r["kind"] == "bank" and r["income"] == 7 and r["spending"] > 90
    row = db.one("SELECT * FROM spending WHERE merchant LIKE 'PAYMENT TO CHASE CARD%'")
    assert row["category"] == "transfer"
    nov = engine.month_summary("2026-11", TODAY)
    assert all(c["id"] != "transfer" for c in nov["categories"])
    assert nov["card_payments"] == 250.0


def test_chase_style_card_sample():
    r = _imp((S / "sample_credit_card.csv").read_bytes(), filename="card.csv")
    assert r["kind"] == "card"
    assert (r["spending"], r["refunds"], r["card_payments"]) == (16, 1, 1)


def test_hand_logged_purchase_is_matched_not_doubled():
    ledger.add_spending(
        [
            {
                "amount": 32.79,
                "category": "dining",
                "note": "Dinner",
                "date": "2026-11-10",
            }
        ]
    )
    r = _imp((S / "sample_bank_checking.csv").read_bytes(), filename="bank.csv")
    assert r["matched_manual"] == 1
    assert (
        db.one("SELECT COUNT(*) n FROM spending WHERE ABS(amount-32.79)<0.001")["n"]
        == 1
    )


# ------------------------------------------------------------------ messy and homemade files
def _read(text, **kw):
    return parse_csv(text.encode() if isinstance(text, str) else text, TODAY, **kw)


def test_semicolons_tabs_and_bars():
    for sep in (";", "\t", "|"):
        p = _read(
            f"Date{sep}Description{sep}Amount\n11/01/2026{sep}STARBUCKS{sep}-5.00\n11/02/2026{sep}WAWA{sep}-30.00\n"
        )
        assert [t["amount"] for t in p["transactions"]] == [-5.0, -30.0], sep


def test_account_details_above_the_header():
    p = _read(
        "Account Name:,Everyday Checking\nAccount Number:,****1234\nDate Range:,11/01/2026 - 11/30/2026\n\n"
        "Date,Description,Amount\n11/03/2026,PUBLIX,-40.10\n11/04/2026,PAYROLL ACME,900.00\n"
    )
    assert [t["description"] for t in p["transactions"]] == ["PUBLIX", "PAYROLL ACME"]


def test_no_header_row_at_all():
    p = _read(
        "11/03/2026,-40.10,*,,PUBLIX SUPER MARKET\n11/04/2026,900.00,*,,ACME PAYROLL\n11/05/2026,-12.00,*,,SHELL OIL\n"
    )
    assert [t["amount"] for t in p["transactions"]] == [-40.10, 900.00, -12.00]
    assert p["transactions"][0]["description"] == "PUBLIX SUPER MARKET"


def test_a_homemade_list_with_no_year_and_no_minus_signs():
    r = _imp(
        b"date,what,cost\n11/3,coffee,4.50\n11/4,groceries,62\nNov 5,gas,$38.00\n",
        filename="my spending.csv",
    )
    assert r["kind"] == "bank" and r["spending"] == 3
    rows = db.q("SELECT date, amount, category FROM spending ORDER BY date")
    assert [(x["date"], x["amount"], x["category"]) for x in rows] == [
        ("2026-11-03", 4.5, "dining"),
        ("2026-11-04", 62.0, "groceries"),
        ("2026-11-05", 38.0, "transport"),
    ]


def test_a_date_with_no_year_that_would_be_in_the_future_is_last_year():
    assert _parse_date("12/25", today=TODAY) == date(2025, 12, 25)
    assert _parse_date("11/29", today=TODAY) == date(2026, 11, 29)


def test_every_amount_shape():
    shapes = {
        "$1,234.56": 1234.56,
        "(12.34)": -12.34,
        "12.34-": -12.34,
        "-$12.34": -12.34,
        "$-12.34": -12.34,
        "12.34 CR": 12.34,
        "12.34 DR": -12.34,
        "1.234,56": 1234.56,
        "12,50": 12.5,
        "USD 5": 5.0,
        "−12.00": -12.0,
        "+7": 7.0,
        " 3 ": 3.0,
    }
    for text, want in shapes.items():
        assert _parse_amount(text) == want, text
    for junk in ("", "abc", "12abc", "1.2.3", "N/A", "--", "99999999999"):
        assert _parse_amount(junk) is None, junk


def test_every_date_shape():
    want = date(2026, 11, 3)
    for text in (
        "2026-11-03",
        "11/03/2026",
        "11/3/26",
        "2026/11/03",
        "20261103",
        "Nov 3, 2026",
        "3 Nov 2026",
        "03-Nov-2026",
        "November 3, 2026",
        "2026-11-03T14:22:00",
        "11/03/2026 2:22 PM",
    ):
        assert _parse_date(text, today=TODAY) == want, text
    assert _parse_date("not a date", today=TODAY) is None
    assert _parse_date("13/45/2026", today=TODAY) is None


def test_day_first_dates_are_recognised_from_the_whole_column():
    p = _read(
        "Date,Description,Amount\n03/11/2026,TESCO,-10.00\n25/11/2026,BOOTS,-4.00\n"
    )
    assert [t["date"] for t in p["transactions"]] == [
        date(2026, 11, 3),
        date(2026, 11, 25),
    ]


def test_debit_and_credit_columns():
    p = _read(
        "Date,Description,Debit,Credit\n11/01/2026,RENT,1200.00,\n11/02/2026,PAYROLL,,2000.00\n"
    )
    assert [t["amount"] for t in p["transactions"]] == [-1200.0, 2000.0]


def test_unsigned_amounts_with_a_type_column():
    p = _read(
        "Date,Description,Type,Amount\n11/01/2026,TARGET,Purchase,25.00\n11/02/2026,PAYMENT,Payment,100.00\n"
        "11/03/2026,TARGET,Return,5.00\n"
    )
    assert [t["amount"] for t in p["transactions"]] == [-25.0, 100.0, 5.0]


def test_quoted_commas_blank_lines_ragged_rows_and_totals():
    p = _read(
        'Date,Description,Amount\n\n11/01/2026,"LOCAL RESTAURANT, LLC",-32.63\n11/02/2026,SHELL\n'
        "11/03/2026,WAWA,-9.00,extra,cells\nTotal,,-41.63\n"
    )
    assert [t["description"] for t in p["transactions"]] == [
        "LOCAL RESTAURANT, LLC",
        "WAWA",
    ]
    assert p["problems"] == {
        "rows without an amount we could read": 1,
        "summary lines (totals or balances)": 1,
    }


def test_bad_rows_are_counted_not_fatal():
    p = _read(
        "Date,Description,Amount\n11/01/2026,A,-1.00\nsoon,B,-2.00\n11/03/2026,C,lots\n"
        "11/04/2026,,-4.00\n11/05/2026,D,0.00\n12/25/2026,E,-5.00\n"
    )
    assert len(p["transactions"]) == 1
    assert p["problems"] == {
        "rows without a date we could read": 1,
        "rows without an amount we could read": 1,
        "rows without a description": 1,
        "rows of $0.00": 1,
        "rows dated in the future": 1,
    }


def test_byte_order_marks_and_other_encodings():
    text = "Date,Description,Amount\n11/01/2026,CAFÉ DU MONDE,-8.00\n"
    for raw in (
        b"\xef\xbb\xbf" + text.encode(),
        text.encode("utf-16"),
        text.encode("cp1252"),
    ):
        p = _read(raw)
        assert p["transactions"][0]["description"].startswith("CAF")


# ------------------------------------------------------------------ files that aren't statements
@pytest.mark.parametrize(
    "raw, words",
    [
        (b"", "empty"),
        (b"   \n\n", "empty"),
        (b"PK\x03\x04" + b"\x00" * 50, "Excel"),
        (b"%PDF-1.7 ...", "PDF"),
        (b"\xd0\xcf\x11\xe0" + b"\x00" * 50, "Excel"),
        (b"<!DOCTYPE html><html><body>hi</body></html>", "web page"),
        (b"\x00\x01\x02binary\x00stuff" * 20, "doesn't look like a CSV"),
        (b"Date,Description,Amount\n", "no transactions"),
        (
            b"name,email,phone\nAna,ana@x.com,555-1234\nBo,bo@x.com,555-9876\n",
            "doesn't look like a list of transactions",
        ),
        (
            b"date,temperature,city\n11/01/2026,71,Naples\n11/02/2026,73,Naples\n",
            "amounts",
        ),
        (b"just one line of words", "no transactions"),
        (
            b"Date,Description,Amount\nsoon,A,lots\nlater,B,many\n",
            "No transactions could be read",
        ),
    ],
)
def test_wrong_files_get_a_plain_message(raw, words):
    with pytest.raises(ImportError_) as e:
        ledger.import_csv(raw, "auto", "x.csv")
    assert words.lower() in str(e.value).lower()


def test_a_wrong_file_names_its_real_columns():
    with pytest.raises(ImportError_) as e:
        ledger.import_csv(b"name,email\nAna,a@x.com\n", "auto", "contacts.csv")
    assert "Its columns are: name, email" in str(e.value)


def test_a_wrong_file_changes_nothing():
    with pytest.raises(ImportError_):
        ledger.import_csv(b"name,email\nAna,ana@x.com\n", "auto", "contacts.csv")
    assert not db.one("SELECT 1 FROM imports") and not db.one("SELECT 1 FROM spending")


def test_an_unclosed_quote_only_spoils_its_own_line():
    p = _read(
        'Date,Description,Amount\n11/01/2026,"BROKEN QUOTE,-1.00\n11/02/2026,WAWA,-9.00\n'
        "11/03/2026,PUBLIX,-20.00\n11/04/2026,SHELL,-30.00\n"
    )
    assert [t["description"] for t in p["transactions"]][-3:] == [
        "WAWA",
        "PUBLIX",
        "SHELL",
    ]


def test_old_mac_line_endings():
    p = _read(
        "Date,Description,Amount\r11/01/2026,WAWA,-9.00\r11/02/2026,SHELL,-30.00\r"
    )
    assert len(p["transactions"]) == 2


def test_hundreds_of_damaged_files_never_crash():
    """Random bytes, random CSV-like text, and the real files with random damage. Each one
    must either import or give a plain message. Nothing else is allowed."""
    import random

    random.seed(11)
    base = [p.read_bytes() for p in F.glob("*.csv")] + [
        p.read_bytes() for p in S.glob("*.csv")
    ]
    alphabet = b',;\t|"\n\r -$().0123456789abcdefABCDEF/:\xc3\xa9\x00'
    for i in range(400):
        if i % 4 == 0:
            raw = bytes(random.randrange(256) for _ in range(random.randrange(0, 300)))
        elif i % 4 == 1:
            raw = bytes(
                random.choice(alphabet) for _ in range(random.randrange(0, 400))
            )
        else:
            b = bytearray(random.choice(base))
            for _ in range(random.randrange(1, 30)):
                pos = random.randrange(len(b)) if b else 0
                r = random.random()
                if r < 0.4 and b:
                    b[pos] = random.choice(alphabet)
                elif r < 0.7:
                    b[pos:pos] = bytes(
                        random.choice(alphabet) for _ in range(random.randrange(1, 6))
                    )
                elif b:
                    del b[pos : pos + random.randrange(1, 20)]
            raw = bytes(b)
        try:
            ledger.import_csv(raw, random.choice(["auto", "bank", "card"]), f"f{i}.csv")
        except ImportError_:
            pass


# ------------------------------------------------------------------ what the review and the AI get from these files
def _with_goal():
    _all_four()
    ledger.create_goal("Savings", 564.39, "2027-02-28", 0)


def test_left_over_comes_first_in_the_review():
    _with_goal()
    f = engine.review_findings("2026-11", TODAY)[0]
    assert f["id"] == "left_over"
    assert (
        f["title"] == "$1,281.55 left after spending in November so far"
    )  # 4,907.18 - 3,625.63
    assert "more than the $564.39 still to go for Savings" in f["detail"]


def test_review_says_what_is_inside_a_category():
    _with_goal()
    f = {x["id"]: x for x in engine.review_findings("2026-11", TODAY)}
    assert "mostly Publix Super Market $430.29 (4 times)" in f["top_everyday"]["detail"]
    assert (
        f["subscriptions"]["title"] == "$32.97 on subscriptions"
    )  # 17.99 + 11.99 + 2.99
    assert f["interest"]["title"] == "$18.50 in credit card interest"
    assert (
        f["total"]["detail"]
        == "That's 45 purchases: $1,820.86 on bills and $1,804.77 on everyday spending."
    )


def test_a_returned_purchase_is_not_listed_as_something_to_cut():
    _with_goal()
    shopping = engine.month_details("2026-11", TODAY)["inside"]["shopping"]
    assert "Best Buy" not in " ".join(p["name"] for p in shopping)


def test_the_daily_tip_points_at_money_already_there():
    _with_goal()
    tip = next(t for t in engine.tips(TODAY) if t["id"] == "spare_money")
    assert (
        tip["title"] == "You had $1,648.73 left over in October"
    )  # 4,907.90 - 3,259.17
    assert tip["action"]["amount"] == 43.90  # this week's plan


def test_the_ai_gets_the_new_facts_and_the_app_guide():
    _with_goal()
    f = engine.facts_for_ai(TODAY)
    assert f["insights"][0].startswith("$1,281.55 left after spending in November")
    assert f["this_month"]["left_over_after_spending"] == "$1,281.55"
    assert (
        f["this_month"]["paid_to_credit_cards_not_counted_as_spending"] == "$1,450.00"
    )
    groceries = next(
        c for c in f["this_month"]["by_category"] if c["category"] == "Groceries"
    )
    assert (
        groceries["kind"] == "everyday (can be cut)"
        and groceries["a_quarter_less_each_month_would_free"] == "$159.50"
    )
    rent = next(
        c for c in f["this_month"]["by_category"] if c["category"] == "Rent & housing"
    )
    assert (
        rent["kind"] == "bill (hard to cut)"
        and "a_quarter_less_each_month_would_free" not in rent
    )
    assert any("Edit goal" in line for line in f["how_the_app_works"])
