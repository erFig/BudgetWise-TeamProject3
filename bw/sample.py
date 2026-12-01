"""A sample person, so the app can be tried without typing a month of data.

Maya is a student who delivers for DoorDash and tutors on the side, so her income comes
whenever it comes (the case that broke the old setup screens). Dates are relative to today,
so the sample always looks current.
"""

from __future__ import annotations

import random
from datetime import date, timedelta

from . import db, ledger

SPOTS = [  # merchant, category, low, high, weight
    ("SQ *GOLDEN BOBA TEA", "dining", 6.0, 9.5, 9),
    ("STARBUCKS STORE 08321", "dining", 5.5, 8.0, 5),
    ("CHIPOTLE 2291", "dining", 11.0, 15.5, 4),
    ("DOORDASH*TACO BELL", "dining", 14.0, 24.0, 3),
    ("PUBLIX #1432 FORT MYERS FL", "groceries", 22.0, 61.0, 5),
    ("WAWA 5123", "transport", 28.0, 44.0, 4),
    ("TARGET 00012345", "shopping", 14.0, 48.0, 3),
    ("AMAZON MKTPL*RT4KL2", "shopping", 9.0, 36.0, 3),
    ("AMC FORT MYERS 12", "entertainment", 13.0, 19.0, 1),
    ("CVS/PHARMACY #0921", "health", 6.0, 18.0, 1),
]


def load() -> None:
    db.reset()
    rng = random.Random(7)
    today = db.today()
    start = today - timedelta(days=58)

    db.set_setting("name", "Maya")
    db.set_setting("demo", True)
    db.set_setting("default_payment", "account")

    goal_start = today - timedelta(days=34)
    gid = db.new_id()
    db.x(
        "INSERT INTO goals(id,name,target,deadline,why,created,status) VALUES(?,?,?,?,?,?,'active')",
        (
            gid,
            "Emergency fund",
            1000.0,
            (today + timedelta(days=96)).isoformat(),
            "So one slow week of deliveries never means missing rent",
            goal_start.isoformat() + "T00:00:00",
        ),
    )
    deposits = [
        (34, 50.0, "Starting amount"),
        (30, 20.0, None),
        (26, 25.0, None),
        (21, 15.0, None),
        (17, 30.0, None),
        (13, 20.0, None),
        (9, 25.0, None),
        (5, 15.0, None),
        (2, 20.0, None),
    ]
    for ago, amt, note in deposits:
        db.x(
            "INSERT INTO fund(id,goal_id,amount,date,note,created) VALUES(?,?,?,?,?,?)",
            (
                db.new_id(),
                gid,
                amt,
                (today - timedelta(days=ago)).isoformat(),
                note,
                db.now(),
            ),
        )

    rows = []
    d = start
    weights = [s[4] for s in SPOTS]
    while d <= today - timedelta(days=1):
        n = rng.choice([0, 1, 1, 2, 2, 3]) + (1 if d.weekday() >= 4 else 0)
        for _ in range(n):
            m, cat, lo, hi, _w = rng.choices(SPOTS, weights)[0]
            amt = round(
                rng.uniform(lo, hi)
                * (1.35 if d.weekday() >= 5 and cat == "dining" else 1),
                2,
            )
            rows.append((d, amt, cat, m))
        d += timedelta(days=1)
    for back in (40, 10):
        rows.append(
            (
                today - timedelta(days=back),
                690.0,
                "housing",
                "ZELLE PAYMENT TO OAK HOLLOW RENT",
            )
        )
        rows.append(
            (today - timedelta(days=back - 3), 11.99, "subscriptions", "SPOTIFY USA")
        )
        rows.append(
            (today - timedelta(days=back - 5), 15.49, "subscriptions", "NETFLIX.COM")
        )
        rows.append(
            (today - timedelta(days=back - 6), 45.0, "utilities", "MINT MOBILE")
        )
    recent_manual = {
        (today - timedelta(days=1)).isoformat(),
        (today - timedelta(days=2)).isoformat(),
    }
    for dd, amt, cat, m in rows:
        iso = dd.isoformat()
        manual = iso in recent_manual and cat in ("dining", "groceries", "transport")
        db.x(
            "INSERT INTO spending(id,date,amount,category,note,merchant,payment,source,created) VALUES(?,?,?,?,?,?,?,?,?)",
            (
                db.new_id(),
                iso,
                amt,
                cat,
                _note(m) if manual else None,
                None if manual else m,
                "account",
                "manual" if manual else "csv",
                db.now(),
            ),
        )

    gigs = []
    d = start
    while d <= today - timedelta(days=1):
        if d.weekday() in (4, 5, 6) and rng.random() < 0.7:
            gigs.append((d, round(rng.uniform(38, 96), 2), "DoorDash"))
        if d.weekday() == 2 and rng.random() < 0.6:
            gigs.append((d, 60.0, "Tutoring"))
        d += timedelta(days=1)
    for dd, amt, note in gigs:
        ledger.add_income(amt, dd.isoformat(), note)


def _note(merchant: str) -> str:
    low = merchant.lower()
    for word, note in (
        ("boba", "Boba"),
        ("starbucks", "Coffee"),
        ("chipotle", "Lunch"),
        ("doordash", "Takeout"),
        ("publix", "Groceries"),
        ("wawa", "Gas"),
    ):
        if word in low:
            return note
    return "Purchase"
