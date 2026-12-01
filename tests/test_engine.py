"""The money engine. Every expected value here is worked out by hand in the comment beside it,
because every number on screen has to be checkable the same way."""

from datetime import date

import pytest

from bw import db, engine, ledger, sample

TODAY = "2026-11-26"  # conftest pins this. A Thursday.


def _goal(target=500, deadline="2027-02-25", saved=0, created=None):
    gid = ledger.create_goal("Trip", target, deadline, saved=saved)
    if created:
        db.x("UPDATE goals SET created=? WHERE id=?", (created + "T00:00:00", gid))
        db.x(
            "UPDATE fund SET date=? WHERE goal_id=? AND note='Starting amount'",
            (created, gid),
        )
    return gid


# ------------------------------------------------------------------ weekly plan
def test_day_one_with_a_deposit_is_on_track():
    # Ed's real case: $500 by a date 13 weeks away, $10 put in on the first day.
    gid = _goal(500, "2027-02-25")  # Nov 26 + 91 days
    ledger.move_fund(gid, 10, TODAY)
    g = engine.goal_status()
    assert g["state"] == "on_track"  # no week has finished, so nobody is behind yet
    assert g["schedule"]["expected"] == 0.0
    assert g["week"]["plan"] == 38.47  # $500 / 13 = $38.4615..., rounded up
    assert g["week"]["added"] == 10.0
    assert g["week"]["left"] == 28.47  # 38.47 - 10
    assert g["to_go"] == 490.0 and g["percent"] == 2  # 10/500 = 2%
    assert g["week"]["math"] == "$500.00 to go ÷ 13 weeks left, rounded up to the cent"


def test_following_the_plan_reaches_the_goal():
    _goal(500, "2027-02-25")
    plan = engine.goal_status()["week"]["plan"]
    assert plan * 13 >= 500  # rounding up never leaves you short


def test_uneven_weeks_use_days():
    _goal(500, "2027-02-24")  # 90 days away, not a whole number of weeks
    g = engine.goal_status()
    assert g["week"]["plan"] == 38.89  # 500 x 7 / 90 = 38.888..., rounded up
    assert (
        g["week"]["math"]
        == "$500.00 to go × 7 days ÷ 90 days left, rounded up to the cent"
    )


def test_plan_stays_the_same_all_week():
    gid = _goal(500, "2027-02-25")
    first = engine.goal_status()["week"]["plan"]
    ledger.move_fund(gid, 30, TODAY)
    g = engine.goal_status()
    assert g["week"]["plan"] == first  # paying in doesn't move this week's target
    assert g["week"]["left"] == 8.47  # 38.47 - 30


def test_starting_amount_is_not_added_this_week():
    _goal(500, "2027-02-25", saved=110)
    g = engine.goal_status()
    assert g["saved"] == 110 and g["week"]["added"] == 0
    assert g["week"]["plan"] == 30.0  # (500 - 110) / 13 = 30.00 exactly


def test_last_week_asks_for_everything_left():
    gid = _goal(500, "2026-11-30")  # 4 days away
    ledger.move_fund(gid, 100, TODAY)
    g = engine.goal_status()
    assert g["week"]["plan"] == 500.0 and g["week"]["left"] == 400.0


# ------------------------------------------------------------------ on track / behind
def test_behind_after_a_week_with_nothing_added():
    _goal(
        500, "2027-02-18", created="2026-11-19"
    )  # 91-day goal that started 7 days ago
    g = engine.goal_status()
    assert g["week"]["number"] == 2 and g["week"]["of"] == 13
    assert g["state"] == "behind"
    assert g["schedule"]["expected"] == 38.46  # 500 x 7 / 91 = 38.4615...
    assert g["schedule"]["behind_by"] == 38.46
    assert g["schedule"]["math"] == "$500.00 goal × 7 days (1 full week) ÷ 91 days"
    first = engine.tips()[0]
    assert first["id"] == "goal_behind" and first["action"]["amount"] == 38.46


def test_following_the_plan_keeps_you_on_track():
    gid = _goal(500, "2027-02-18", created="2026-11-19")
    ledger.move_fund(gid, 38.47, "2026-11-20")  # paid last week's plan
    assert engine.goal_status()["state"] == "on_track"  # 38.47 >= 38.46


def test_mid_week_never_counts_against_you():
    _goal(500, "2027-02-18", created="2026-11-23")  # started 3 days ago, nothing in yet
    assert engine.goal_status()["state"] == "on_track"  # the first week isn't over


# ------------------------------------------------------------------ other states
def test_no_date():
    _goal(600, None)
    g = engine.goal_status()
    assert (
        g["state"] == "no_date" and g["week"]["plan"] is None and g["schedule"] is None
    )
    assert engine.tips()[0]["id"] == "no_date"


def test_past_deadline():
    gid = _goal(500, "2026-12-01")
    db.x("UPDATE goals SET deadline='2026-11-20' WHERE id=?", (gid,))
    g = engine.goal_status()
    assert g["state"] == "past_deadline" and g["week"]["plan"] is None
    assert engine.tips()[0]["id"] == "goal_past"


def test_done_and_percent_never_rounds_up_to_100():
    gid = _goal(500, "2027-02-25")
    ledger.move_fund(gid, 499.99, TODAY)
    assert engine.goal_status()["percent"] == 99  # not "100%" until it really is
    ledger.move_fund(gid, 0.01, TODAY)
    g = engine.goal_status()
    assert g["state"] == "done" and g["percent"] == 100
    assert engine.tips()[0]["id"] == "goal_done"


def test_taking_money_out_counts():
    gid = _goal(500, "2027-02-25")
    ledger.move_fund(gid, 50, TODAY)
    ledger.move_fund(gid, -20, TODAY)
    g = engine.goal_status()
    assert g["saved"] == 30 and g["week"]["added"] == 30


# ------------------------------------------------------------------ spending by month
def _spend(amount, category, day, note=None):
    ledger.add_spending(
        [{"amount": amount, "category": category, "date": day, "note": note}]
    )


def test_month_totals_and_categories():
    _spend(40, "dining", "2026-11-03")
    _spend(60, "groceries", "2026-11-04")
    _spend(100, "dining", "2026-11-05")
    _spend(5, "dining", "2026-10-30")  # a different month
    m = engine.month_summary("2026-11")
    assert m["total"] == 200.0 and m["count"] == 3
    assert m["top"] == {
        "id": "dining",
        "label": "Dining & coffee",
        "amount": 140.0,
        "share": 70,
        "everyday": True,
    }
    assert (
        m["is_current"] and m["previous"] is None
    )  # never compare a month that isn't over
    assert [d["amount"] for d in m["days"][2:5]] == [40.0, 60.0, 100.0]
    assert len(m["days"]) == 26  # Nov 1 to today, Nov 26


def test_card_payments_are_not_spending():
    _spend(30, "dining", "2026-11-03")
    db.x(
        "INSERT INTO spending(id,date,amount,category,note,payment,source,created) "
        "VALUES('cp','2026-11-04',250,'transfer','Credit card payment','account','csv','x')"
    )
    m = engine.month_summary("2026-11")
    assert m["total"] == 30.0 and m["card_payments"] == 250.0


def test_compare_only_when_both_months_are_complete():
    _spend(100, "dining", "2026-09-20")  # September is only partly covered
    _spend(200, "dining", "2026-10-10")
    assert engine.month_summary("2026-10")["previous"] is None
    _spend(50, "dining", "2026-09-01")  # now September is covered from day 1
    prev = engine.month_summary("2026-10")["previous"]
    assert prev["total"] == 150.0 and prev["change"] == 50.0


def test_cut_suggestions_never_point_at_bills():
    for d in range(1, 8):
        _spend(10, "dining", f"2026-11-0{d}")
    _spend(690, "housing", "2026-11-02", "Rent")
    gid = _goal(500, "2027-02-25")
    tip = next(t for t in engine.tips() if t["id"] == "top_category")
    assert tip["numbers"]["category"] == "Dining & coffee"  # not rent
    assert tip["numbers"]["quarter"] == 17.5  # $70 / 4
    findings = {f["id"]: f for f in engine.review_findings("2026-11")}
    assert (
        "Rent" in findings["top_category"]["title"]
        and "quarter" not in findings["top_category"]["detail"]
    )
    assert "Dining" in findings["top_everyday"]["title"]
    assert (
        findings["biggest"]["title"] == "Biggest everyday purchase: $10.00"
    )  # not the $690 rent
    assert (
        findings["total"]["detail"]
        == "That's 8 purchases: $690.00 on bills and $70.00 on everyday spending."
    )


def test_rounding_is_half_up():
    assert (
        engine.r2(97.275) == 97.28
        and engine.r2(2.675) == 2.68
        and engine.r2(1.005) == 1.01
    )


# ------------------------------------------------------------------ can I afford it, and what the AI sees
def test_can_afford_uses_only_numbers_on_screen():
    gid = _goal(500, "2027-02-25")
    ledger.move_fund(gid, 10, TODAY)
    text = engine.can_afford(60)["text"]
    assert text.startswith(
        "$60.00 is 12% of the $490.00 you still need for Trip."
    )  # 60/490 = 12.2%
    assert "about 1.6 weeks of your plan ($38.47 a week)" in text  # 60/38.47 = 1.56


def test_ai_fact_sheet_holds_only_written_money():
    gid = _goal(500, "2027-02-25")
    ledger.move_fund(gid, 5.5, TODAY)
    _spend(12.5, "dining", TODAY)
    f = engine.facts_for_ai()
    assert f["goal"]["saved"] == "$5.50" and f["goal"]["still_to_go"] == "$494.50"
    assert f["goal"]["this_week"]["plan"] == "$38.47"

    def numbers(v):
        if isinstance(v, dict):
            return [x for y in v.values() for x in numbers(y)]
        if isinstance(v, list):
            return [x for y in v for x in numbers(y)]
        return [v] if isinstance(v, float) else []

    assert numbers(f) == []  # no bare floats the AI could misread


def test_sample_person_has_checkable_numbers():
    sample.load()
    g = engine.goal_status()
    s = g["schedule"]
    days = (date.fromisoformat(g["deadline"]) - date.fromisoformat(g["created"])).days
    assert s["expected"] == engine.r2(g["target"] * s["finished_weeks"] * 7 / days)
    assert g["state"] in ("on_track", "behind")
    assert engine.months_with_data()[:2] == ["2026-11", "2026-10"]
