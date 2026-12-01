"""The money engine: every number BudgetWise shows comes from here. Plain Python, no AI.

Every number follows a rule simple enough to check by hand, and the screen shows that rule
under the number. Nothing here forecasts or guesses: if there isn't enough data for a number,
it is left out and the screen says why.

The goal's weeks
  A goal's weeks start on the day it was created: week 1 is that day and the six after it.
  "This week" is the current one of those weeks.

Weekly plan (needs a goal date)
  What was still to go when this week started, spread evenly over the time left:
      to go at the start of this week  ÷  weeks left       (rounded up to the cent)
  So following the plan every week reaches the goal exactly on the date.

On track or behind (needs a goal date)
  Saving evenly from the start date to the goal date, by the end of last week you'd have:
      goal amount × days in finished weeks ÷ days in the whole goal
  If you have at least that, you're on track. If not, the difference is how far behind you are.
  On the first week nobody can be behind, because no week has finished yet.

Spending
  Totals for one calendar month. Bills and everything else count; card payments don't,
  because the purchases on the card are counted already.
"""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from . import db
from .categories import label, merchant_key, pretty_merchant

NOT_SPENDING = ("transfer", "income")
# Bills you can't simply spend less on this week. Cut suggestions never point at these.
FIXED = {"housing", "utilities", "insurance", "debt_payment", "education", "fees"}
MONTHS = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]


# ------------------------------------------------------------------ small helpers
def r2(v: float) -> float:
    """Round to the cent the way people do by hand: halves go up ($97.275 -> $97.28)."""
    return (
        float(
            Decimal(repr(round(float(v), 6))).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
        )
        + 0.0
    )


def up(v: float) -> float:
    """Round UP to the cent, so following a plan always reaches the goal."""
    return math.ceil(round(v * 100, 6)) / 100


def money(v: float | None) -> str:
    if v is None:
        return "—"
    sign = "-" if v < 0 else ""
    return f"{sign}${abs(v):,.2f}"


def nice(d: date | str | None) -> str | None:
    if d is None:
        return None
    if isinstance(d, str):
        d = date.fromisoformat(d)
    return (
        d.strftime("%a, %b ")
        + str(d.day)
        + (d.strftime(", %Y") if d.year != db.today().year else "")
    )


def short(d: date) -> str:
    return d.strftime("%b ") + str(d.day)


def _span(start: date, end: date) -> str:
    return f"{short(start)} – {short(end)}"


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


# ------------------------------------------------------------------ goal
def active_goal() -> dict | None:
    g = db.one(
        "SELECT * FROM goals WHERE status='active' ORDER BY created DESC LIMIT 1"
    )
    if not g:
        return None
    g["saved"] = r2(
        db.one(
            "SELECT COALESCE(SUM(amount),0) s FROM fund WHERE goal_id=?", (g["id"],)
        )["s"]
    )
    return g


def _added_between(goal_id: str, start: date, end: date) -> float:
    """Money put in (minus money taken out) between two days. The starting amount entered at
    setup is money saved before the goal began, so it never counts as 'added this week'.
    """
    return r2(
        db.one(
            "SELECT COALESCE(SUM(amount),0) s FROM fund WHERE goal_id=? AND date>=? AND date<=? "
            "AND COALESCE(note,'')!='Starting amount'",
            (goal_id, start.isoformat(), end.isoformat()),
        )["s"]
    )


def goal_status(today: date | None = None) -> dict | None:
    today = today or db.today()
    g = active_goal()
    if not g:
        return None
    target, saved = r2(g["target"]), g["saved"]
    to_go = r2(max(0.0, target - saved))
    percent = 100 if saved >= target else max(0, int(saved * 100 // target))
    created = date.fromisoformat(g["created"][:10])
    deadline = date.fromisoformat(g["deadline"]) if g["deadline"] else None

    # the goal's own weeks
    week_index = max(0, (today - created).days) // 7
    week_start = created + timedelta(days=7 * week_index)
    week_end = week_start + timedelta(days=6)
    added = _added_between(g["id"], week_start, week_end)
    total_weeks = math.ceil(max(1, (deadline - created).days) / 7) if deadline else None

    out = {
        "id": g["id"],
        "name": g["name"],
        "why": g["why"],
        "target": target,
        "saved": saved,
        "to_go": to_go,
        "percent": percent,
        "created": created.isoformat(),
        "deadline": g["deadline"],
        "deadline_text": nice(deadline),
        "days_left": (deadline - today).days if deadline else None,
        "week": {
            "number": week_index + 1,
            "of": total_weeks,
            "start": week_start.isoformat(),
            "end": week_end.isoformat(),
            "dates": _span(week_start, week_end),
            "added": added,
            "plan": None,
            "left": None,
            "done": False,
            "math": None,
        },
        "schedule": None,
    }

    if to_go <= 0:
        out["state"] = "done"
        return out
    if not deadline:
        out["state"] = "no_date"
        return out
    if today > deadline:
        out["state"] = "past_deadline"
        return out

    # weekly plan: what was to go when this week started, spread over the time left
    to_go_at_start = r2(max(0.0, target - (saved - added)))
    days_left = max(1, (deadline - week_start).days)
    if days_left <= 7:
        plan = up(to_go_at_start)
        plan_math = f"This is the last week, so it's everything still to go: {money(to_go_at_start)}"
    elif days_left % 7 == 0:
        plan = up(to_go_at_start / (days_left // 7))
        plan_math = f"{money(to_go_at_start)} to go ÷ {days_left // 7} weeks left"
    else:
        plan = up(to_go_at_start * 7 / days_left)
        plan_math = f"{money(to_go_at_start)} to go × 7 days ÷ {days_left} days left"
    left = r2(max(0.0, plan - added))
    out["week"].update(
        {
            "plan": plan,
            "left": left,
            "done": left <= 0,
            "math": plan_math
            + (", rounded up to the cent" if not plan_math.startswith("This") else ""),
        }
    )

    # on track: compare with saving evenly, counting only finished weeks
    total_days = max(1, (deadline - created).days)
    finished_days = min(total_days, week_index * 7)
    expected = r2(target * finished_days / total_days)
    behind_by = r2(max(0.0, expected - saved))
    if finished_days == 0:
        sched_math = "No week has finished yet, so you can't be behind."
    else:
        weeks = "1 full week" if week_index == 1 else f"{week_index} full weeks"
        sched_math = (
            f"{money(target)} goal × {finished_days} days ({weeks}) ÷ {total_days} days"
        )
    out["schedule"] = {
        "expected": expected,
        "behind_by": behind_by,
        "finished_weeks": week_index,
        "math": sched_math,
    }
    out["state"] = "behind" if behind_by > 0 else "on_track"
    return out


# ------------------------------------------------------------------ spending by month
def _month_bounds(month: str) -> tuple[date, date]:
    y, m = map(int, month.split("-"))
    start = date(y, m, 1)
    nxt = date(y + (m == 12), m % 12 + 1, 1)
    return start, nxt - timedelta(days=1)


def month_label(month: str) -> str:
    y, m = map(int, month.split("-"))
    return f"{MONTHS[m - 1]} {y}"


def months_with_data(today: date | None = None) -> list[str]:
    today = today or db.today()
    rows = db.q(
        "SELECT DISTINCT substr(date,1,7) m FROM spending WHERE category NOT IN (?,?) AND date<=? "
        "ORDER BY m DESC",
        (*NOT_SPENDING, today.isoformat()),
    )
    return [r["m"] for r in rows]


def _spending_rows(start: date, end: date) -> list[dict]:
    return db.q(
        "SELECT * FROM spending WHERE date>=? AND date<=? AND category NOT IN (?,?) ORDER BY date",
        (start.isoformat(), end.isoformat(), *NOT_SPENDING),
    )


def _title(r: dict) -> str:
    return (
        pretty_merchant(r["merchant"])
        if r["merchant"]
        else (r["note"] or label(r["category"])).strip().title()
    )


def month_summary(month: str, today: date | None = None) -> dict:
    today = today or db.today()
    start, last = _month_bounds(month)
    end = min(last, today)
    rows = _spending_rows(start, end)
    is_current = start <= today <= last

    by_cat = _net_by_category(rows)
    total = r2(sum(by_cat.values()))
    cats = [
        {
            "id": c,
            "label": label(c),
            "amount": r2(v),
            "share": round(v / total * 100) if total else 0,
            "everyday": c not in FIXED,
        }
        for c, v in sorted(by_cat.items(), key=lambda kv: -kv[1])
    ]
    buys = [r for r in rows if r["amount"] > 0]
    back = [r for r in rows if r["amount"] < 0]
    everyday = [c for c in cats if c["everyday"] and c["id"] != "other"]

    by_day = defaultdict(float)
    for r in rows:
        by_day[r["date"]] += r["amount"]
    days = (
        [
            {
                "date": (start + timedelta(days=i)).isoformat(),
                "day": i + 1,
                "amount": r2(
                    max(0.0, by_day.get((start + timedelta(days=i)).isoformat(), 0.0))
                ),
            }
            for i in range((end - start).days + 1)
        ]
        if end >= start
        else []
    )

    # Rent is always the biggest purchase, so name the biggest everyday one instead.
    biggest = max(
        (r for r in buys if r["category"] not in FIXED),
        key=lambda r: r["amount"],
        default=None,
    )
    places = defaultdict(lambda: {"amount": 0.0, "count": 0})
    for r in buys:
        if r["merchant"]:  # only real merchant names from a statement
            p = places[merchant_key(r["merchant"])]
            p["name"] = pretty_merchant(r["merchant"])
            p["amount"] += r["amount"]
            p["count"] += 1
    frequent = max(
        places.values(), key=lambda p: (p["count"], p["amount"]), default=None
    )
    if frequent and frequent["count"] < 4:
        frequent = None

    # Compare with the month before only when both months are complete and fully covered.
    # A month in progress, or a statement that starts mid-month, would make a false comparison.
    previous = None
    p_start, p_last = _month_bounds(f"{(start - timedelta(days=1)):%Y-%m}")
    first = db.one(
        "SELECT MIN(date) d FROM spending WHERE category NOT IN (?,?)", NOT_SPENDING
    )["d"]
    if not is_current and first and date.fromisoformat(first) <= p_start:
        p_total = r2(sum(_net_by_category(_spending_rows(p_start, p_last)).values()))
        previous = {
            "month": f"{p_start:%Y-%m}",
            "label": MONTHS[p_start.month - 1],
            "total": p_total,
            "change": r2(total - p_total),
        }

    card_payments = r2(
        db.one(
            "SELECT COALESCE(SUM(amount),0) s FROM spending WHERE category='transfer' "
            "AND note='Credit card payment' AND date>=? AND date<=?",
            (start.isoformat(), end.isoformat()),
        )["s"]
    )
    income = db.one(
        "SELECT COALESCE(SUM(amount),0) s, COUNT(*) n FROM income WHERE date>=? AND date<=?",
        (start.isoformat(), end.isoformat()),
    )
    to_savings = r2(
        db.one(
            "SELECT COALESCE(SUM(amount),0) s FROM spending WHERE category='transfer' "
            "AND note='Transfer to savings' AND date>=? AND date<=?",
            (start.isoformat(), end.isoformat()),
        )["s"]
    )
    return {
        "month": month,
        "label": month_label(month),
        "name": MONTHS[start.month - 1],
        "is_current": is_current,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "range": _span(start, end),
        "total": total,
        "count": len(buys),
        "categories": cats,
        "refunds": {"total": r2(-sum(r["amount"] for r in back)), "count": len(back)},
        "top": cats[0] if cats else None,
        "top_everyday": everyday[0] if everyday else None,
        "biggest": (
            {
                "title": _title(biggest),
                "amount": r2(biggest["amount"]),
                "date": biggest["date"],
                "date_text": short(date.fromisoformat(biggest["date"])),
            }
            if biggest
            else None
        ),
        "frequent": (
            {
                "name": frequent["name"],
                "count": frequent["count"],
                "amount": r2(frequent["amount"]),
            }
            if frequent
            else None
        ),
        "previous": previous,
        "days": days,
        "card_payments": card_payments,
        "has_card_import": bool(db.one("SELECT 1 FROM imports WHERE kind='card'")),
        "money_in": {"total": r2(income["s"]), "count": income["n"]},
        "transfers_out": to_savings,
        # Only when money in is known: without it, 'left over' would just be minus the spending.
        "left_over": r2(income["s"] - total) if income["n"] else None,
    }


def _net_by_category(rows: list[dict]) -> dict[str, float]:
    """Spending per category, with refunds taken off. A refund can bring a category down to
    zero but never below it, so a return in a month with no other purchase there doesn't
    make spending look smaller than nothing."""
    by_cat = defaultdict(float)
    for r in rows:
        by_cat[r["category"]] += r["amount"]
    return {c: v for c, v in by_cat.items() if v > 0.004}


def _name_of(r: dict) -> str:
    return (
        pretty_merchant(r["merchant"])
        if r["merchant"]
        else (r["note"] or label(r["category"])).strip().title()
    )


def month_details(month: str, today: date | None = None) -> dict:
    """What is inside a month, for the review and the AI: the main places in each category,
    bills against everyday spending, subscriptions, cash taken out and card interest."""
    today = today or db.today()
    start, last = _month_bounds(month)
    rows = _spending_rows(start, min(last, today))
    places: dict[str, dict[str, dict]] = defaultdict(dict)
    for r in rows:
        if r["amount"] <= 0:
            continue
        name = _name_of(r)
        key = merchant_key(r["merchant"]) if r["merchant"] else name.upper()
        p = places[r["category"]].setdefault(
            key, {"name": name, "amount": 0.0, "count": 0}
        )
        p["amount"] += r["amount"]
        p["count"] += 1
    # A refund comes off the store it came from (same first word: "BEST BUY ONLINE RETURN" and
    # "BEST BUY ONLINE"), so a returned purchase doesn't look like something to cut.
    for r in rows:
        if r["amount"] >= 0 or not r["merchant"]:
            continue
        first = merchant_key(r["merchant"]).split()[0]
        match = next(
            (v for k, v in places[r["category"]].items() if k.split()[0] == first), None
        )
        if match:
            match["amount"] += r["amount"]
    inside = {
        c: sorted(
            (
                {**v, "amount": r2(v["amount"])}
                for v in ps.values()
                if v["amount"] > 0.004
            ),
            key=lambda v: -v["amount"],
        )
        for c, ps in places.items()
    }
    net = _net_by_category(rows)
    bills = r2(sum(v for c, v in net.items() if c in FIXED))
    subs = inside.get("subscriptions", [])
    cash = r2(
        sum(
            r["amount"]
            for r in rows
            if r["amount"] > 0
            and re.search(r"\bATM\b|CASH WITHDRAW", (r["merchant"] or "").upper())
        )
    )
    interest = r2(
        sum(
            r["amount"]
            for r in rows
            if r["amount"] > 0
            and re.search(
                r"INTEREST CHARGE|PURCHASE INTEREST|FINANCE CHARGE",
                (r["merchant"] or "").upper(),
            )
        )
    )
    return {
        "inside": inside,
        "bills": bills,
        "everyday": r2(sum(net.values()) - bills),
        "subscriptions": subs,
        "cash": cash,
        "interest": interest,
    }


def _places_text(ps: list[dict], n: int = 3) -> str:
    """'Publix $430.29 (4 times), Whole Foods $67.76'"""
    return ", ".join(
        f"{p['name']} {money(p['amount'])}"
        + (f" ({p['count']} times)" if p["count"] > 1 else "")
        for p in ps[:n]
    )


def month_entries(month: str) -> list[dict]:
    start, last = _month_bounds(month)
    return [
        e for e in activity(2000) if start.isoformat() <= e["date"] <= last.isoformat()
    ]


# ------------------------------------------------------------------ facts the code found
def _fact(id_, kind, title, detail, action=None, numbers=None):
    return {
        "id": id_,
        "kind": kind,
        "title": title,
        "detail": detail,
        "action": action,
        "numbers": numbers or {},
    }


GOAL_FIRST = ("goal_done", "goal_past", "goal_behind")


def tips(today: date | None = None) -> list[dict]:
    """Short, true statements about the goal and spending, most important first. The daily
    coach message is written about one of these, and only these."""
    today = today or db.today()
    gs = goal_status(today)
    out = []
    if gs:
        name, wk = gs["name"], gs["week"]
        if gs["state"] == "done":
            out.append(
                _fact(
                    "goal_done",
                    "good",
                    f"You reached {name}!",
                    f"You saved {money(gs['saved'])}. When you're ready, start your next goal on the You page.",
                    {"label": "Start a new goal", "to": "/you"},
                )
            )
        elif gs["state"] == "past_deadline":
            out.append(
                _fact(
                    "goal_past",
                    "high",
                    f"The date for {name} has passed",
                    f"You have {money(gs['saved'])} of {money(gs['target'])}. Pick a new date on the You "
                    f"page to get a fresh weekly plan.",
                    {"label": "Pick a new date", "to": "/you"},
                )
            )
        elif gs["state"] == "behind":
            s = gs["schedule"]
            out.append(
                _fact(
                    "goal_behind",
                    "high",
                    f"You're {money(s['behind_by'])} behind on {name}",
                    f"By now you'd want {money(s['expected'])} saved. You have {money(gs['saved'])}. "
                    f"Adding {money(s['behind_by'])} catches you up.",
                    {
                        "label": f"Add {money(s['behind_by'])}",
                        "action": "fund",
                        "amount": s["behind_by"],
                    },
                    {
                        "expected": s["expected"],
                        "saved": gs["saved"],
                        "behind_by": s["behind_by"],
                    },
                )
            )
        if gs["state"] in ("on_track", "behind") and wk["plan"]:
            if wk["done"]:
                out.append(
                    _fact(
                        "week_done",
                        "good",
                        "This week's plan is done",
                        f"You've put in this week's {money(wk['plan'])} for {name}. "
                        f"Anything extra gets you there with room to spare.",
                        {"label": "Add a little extra", "action": "fund"},
                    )
                )
            else:
                out.append(
                    _fact(
                        "week_left",
                        "medium",
                        f"{money(wk['left'])} to go this week",
                        f"This week's plan for {name} is {money(wk['plan'])}. "
                        f"You've added {money(wk['added'])} so far.",
                        {
                            "label": f"Add {money(wk['left'])}",
                            "action": "fund",
                            "amount": wk["left"],
                        },
                        {"plan": wk["plan"], "added": wk["added"], "left": wk["left"]},
                    )
                )
        if gs["state"] == "no_date":
            out.append(
                _fact(
                    "no_date",
                    "low",
                    "Add a date to get a weekly plan",
                    f"You have {money(gs['saved'])} of {money(gs['target'])} for {name}. With a goal "
                    f"date, BudgetWise can tell you how much to put in each week.",
                    {"label": "Add a date", "to": "/you"},
                )
            )

    month = f"{today:%Y-%m}"
    ms = month_summary(month, today)
    if (
        gs
        and gs["state"] in ("on_track", "behind")
        and gs["week"]["plan"]
        and not gs["week"]["done"]
    ):
        # A finished month says more than one in progress, so use last month when it has money in.
        prev = month_summary(
            f"{(today.replace(day=1) - timedelta(days=1)):%Y-%m}", today
        )
        src = prev if prev["left_over"] is not None and prev["left_over"] > 0 else ms
        need = (
            gs["schedule"]["behind_by"]
            if gs["state"] == "behind"
            else gs["week"]["left"]
        )
        if src["left_over"] is not None and src["left_over"] >= need > 0:
            so_far = " so far" if src["is_current"] else ""
            out.append(
                _fact(
                    "spare_money",
                    "good",
                    f"You had {money(src['left_over'])} left over in {src['name']}{so_far}",
                    f"{money(src['money_in']['total'])} came in and {money(src['total'])} was spent. "
                    f"Moving {money(need)} of it to {gs['name']} now "
                    f"{'catches you up' if gs['state'] == 'behind' else 'finishes this week'}.",
                    {"label": f"Add {money(need)}", "action": "fund", "amount": need},
                    {"left_over": src["left_over"], "need": need},
                )
            )
    if ms["top_everyday"] and ms["count"] >= 5:
        t = ms["top_everyday"]
        quarter = r2(t["amount"] / 4)
        goal = f"for {gs['name']}" if gs else "to save"
        out.append(
            _fact(
                "top_category",
                "medium",
                f"{t['label']} is your biggest everyday spending",
                f"{money(t['amount'])} so far in {ms['name']}. Spending a quarter less there "
                f"would leave {money(quarter)} more {goal}.",
                {"label": "See my spending", "to": "/spending"},
                {"category": t["label"], "amount": t["amount"], "quarter": quarter},
            )
        )
    if not db.one(
        "SELECT 1 FROM spending WHERE date>=? LIMIT 1",
        ((today - timedelta(days=6)).isoformat(),),
    ):
        out.append(
            _fact(
                "log_spending",
                "low",
                "Log what you spend",
                "Nothing logged in the last week. A few days of logging shows where your money goes, "
                "or upload a bank statement to see it right away.",
                {"label": "Log spending", "action": "log"},
            )
        )
    return out


def _mostly(det: dict, cat: str) -> str:
    ps = det["inside"].get(cat) or []
    return f", mostly {_places_text(ps, 2)}" if ps else ""


def _left_over_fact(ms: dict, gs: dict | None) -> dict | None:
    """Money in minus spending, and what that means for the goal. Only when money in is known."""
    if ms["left_over"] is None:
        return None
    so_far = " so far" if ms["is_current"] else ""
    left = ms["left_over"]
    if left < 0:
        return _fact(
            "left_over",
            "high",
            f"{money(-left)} more went out than came in, {ms['name']}{so_far}",
            f"{money(ms['money_in']['total'])} came in and {money(ms['total'])} was spent.",
        )
    detail = (
        f"{money(ms['money_in']['total'])} came in and {money(ms['total'])} was spent."
    )
    if gs and gs["state"] != "done" and gs["to_go"] > 0:
        if left >= gs["to_go"]:
            detail += f" That's more than the {money(gs['to_go'])} still to go for {gs['name']}."
        elif gs["week"]["plan"]:
            weeks = int(left // gs["week"]["plan"])
            if weeks >= 1:
                detail += (
                    f" That would cover {_plural(weeks, 'week')} of your {money(gs['week']['plan'])} "
                    f"weekly plan for {gs['name']}."
                )
    return _fact(
        "left_over",
        "good",
        f"{money(left)} left after spending in {ms['name']}{so_far}",
        detail,
        (
            {"label": "Add to my fund", "action": "fund"}
            if gs and gs["state"] != "done"
            else None
        ),
    )


def review_findings(month: str, today: date | None = None) -> list[dict]:
    """What the code found in one month of spending. The AI review is written from these."""
    ms = month_summary(month, today)
    if not ms["count"]:
        return []
    det = month_details(month, today)
    so_far = " so far" if ms["is_current"] else ""
    out = []
    left = _left_over_fact(ms, goal_status(today))
    if left:
        out.append(left)
    out.append(
        _fact(
            "total",
            "low",
            f"{money(ms['total'])} spent in {ms['name']}{so_far}",
            f"That's {_plural(ms['count'], 'purchase')}: {money(det['bills'])} on bills and "
            f"{money(det['everyday'])} on everyday spending.",
        )
    )
    t, e = ms["top"], ms["top_everyday"]
    if t and e and t["id"] == e["id"]:
        out.append(
            _fact(
                "top_everyday",
                "medium",
                f"{t['label']} was the biggest category",
                f"{money(t['amount'])}, which is {t['share']}% of your spending{_mostly(det, t['id'])}. "
                f"Spending a quarter less there would free up {money(r2(t['amount'] / 4))} a month.",
            )
        )
    else:
        if t:
            out.append(
                _fact(
                    "top_category",
                    "low",
                    f"{t['label']} was the biggest category",
                    f"{money(t['amount'])}, which is {t['share']}% of your spending.",
                )
            )
        if e:
            out.append(
                _fact(
                    "top_everyday",
                    "medium",
                    f"{e['label']} was the biggest everyday spending",
                    f"{money(e['amount'])} in {ms['name']}{_mostly(det, e['id'])}. Spending a quarter less "
                    f"there would free up {money(r2(e['amount'] / 4))} a month.",
                )
            )
    if ms["biggest"]:
        b = ms["biggest"]
        out.append(
            _fact(
                "biggest",
                "low",
                f"Biggest everyday purchase: {money(b['amount'])}",
                f"{b['title']} on {b['date_text']}.",
            )
        )
    if ms["frequent"]:
        f = ms["frequent"]
        out.append(
            _fact(
                "frequent",
                "medium",
                f"{f['count']} visits to {f['name']}",
                f"They added up to {money(f['amount'])}.",
            )
        )
    if ms["previous"]:
        p = ms["previous"]
        word = "more" if p["change"] > 0 else "less"
        out.append(
            _fact(
                "vs_previous",
                "good" if p["change"] < 0 else "medium",
                f"{money(abs(p['change']))} {word} than {p['label']}",
                f"{money(ms['total'])} in {ms['name']} vs {money(p['total'])} in {p['label']}.",
            )
        )
    if det["subscriptions"]:
        subs = det["subscriptions"]
        total = r2(sum(s["amount"] for s in subs))
        out.append(
            _fact(
                "subscriptions",
                "medium",
                f"{money(total)} on subscriptions",
                f"{_places_text(subs, 6)}. Cancelling one you don't use saves its cost every month.",
            )
        )
    fees = next((c for c in ms["categories"] if c["id"] == "fees"), None)
    if fees and det["interest"]:
        out.append(
            _fact(
                "interest",
                "high",
                f"{money(det['interest'])} in credit card interest",
                "Interest buys nothing. Paying the card's full balance each month stops it.",
            )
        )
    elif fees:
        out.append(
            _fact(
                "fees",
                "high",
                f"{money(fees['amount'])} in bank fees",
                "Fees buy nothing. Ask your bank about low-balance alerts to avoid them.",
            )
        )
    if ms["card_payments"] and not ms["has_card_import"]:
        out.append(
            _fact(
                "card_hidden",
                "low",
                f"{money(ms['card_payments'])} went to credit card payments",
                "Upload your credit card statement too, so BudgetWise can see what that money bought.",
            )
        )
    return out


# ------------------------------------------------------------------ can I afford it?
def can_afford(amount: float, today: date | None = None) -> dict:
    """Not yes or no: what this purchase means for the goal, using only numbers already on screen."""
    gs = goal_status(today)
    amount = r2(amount)
    out = {"amount": amount, "text": ""}
    if not gs:
        out["text"] = (
            f"Set up a savings goal and I can tell you what {money(amount)} means for it."
        )
        return out
    name = gs["name"]
    if gs["state"] == "done":
        out["text"] = (
            f"You've already reached {name}, so {money(amount)} won't set your goal back."
        )
        return out
    if amount >= gs["to_go"]:
        share = f"That's more than the {money(gs['to_go'])} you still need for {name}."
    else:
        share = f"{money(amount)} is {round(amount / gs['to_go'] * 100)}% of the {money(gs['to_go'])} you still need for {name}."
    plan = gs["week"]["plan"]
    if plan:
        weeks = amount / plan
        if weeks < 1:
            share += f" It's {round(weeks * 100)}% of one week of your plan ({money(plan)} a week)."
        else:
            share += (
                f" It's about {weeks:.1f} weeks of your plan ({money(plan)} a week)."
            )
    out["text"] = (
        share
        + " It's your call: if you buy it, adding the same amount to your fund keeps you where you are."
    )
    return out


# ------------------------------------------------------------------ activity and today
def activity(limit: int = 300) -> list[dict]:
    rows = []
    for r in db.q(
        "SELECT * FROM spending ORDER BY date DESC, created DESC LIMIT ?", (limit,)
    ):
        rows.append(
            {
                "id": r["id"],
                "kind": "spend",
                "date": r["date"],
                "amount": -r["amount"],
                "title": (
                    pretty_merchant(r["merchant"])
                    if r["merchant"]
                    else (r["note"] or label(r["category"]))
                ),
                "category": r["category"],
                "note": r["note"],
                "payment": r["payment"],
                "source": r["source"],
                "refund": r["amount"] < 0,
                "created": r["created"],
            }
        )
    for r in db.q("SELECT * FROM income ORDER BY date DESC LIMIT ?", (limit,)):
        rows.append(
            {
                "id": r["id"],
                "kind": "income",
                "date": r["date"],
                "amount": r["amount"],
                "title": r["note"] or "Money in",
                "category": "income",
                "source": r["source"],
                "created": r["created"],
            }
        )
    for r in db.q(
        "SELECT f.*, g.name goal FROM fund f JOIN goals g ON g.id=f.goal_id ORDER BY f.date DESC LIMIT ?",
        (limit,),
    ):
        rows.append(
            {
                "id": r["id"],
                "kind": "fund",
                "date": r["date"],
                "amount": r["amount"],
                "title": (
                    f"Starting amount for {r['goal']}"
                    if r["note"] == "Starting amount"
                    else ("Added to " if r["amount"] > 0 else "Took from ") + r["goal"]
                ),
                "category": "fund",
                "note": r["note"],
                "source": "manual",
                "created": r["created"],
            }
        )
    rows.sort(key=lambda r: (r["date"], r["created"]), reverse=True)
    return rows[:limit]


def logged_on(d: date) -> bool:
    iso = d.isoformat()
    return any(
        db.one(f"SELECT 1 FROM {t} WHERE date=? LIMIT 1", (iso,))
        for t in ("spending", "income", "fund")
    )


def quick_buttons() -> list[dict]:
    """The user's most common hand-logged purchases, as one-tap buttons."""
    rows = db.q(
        "SELECT note, category, amount FROM spending WHERE source='manual' AND note IS NOT NULL AND note!='' "
        "ORDER BY created DESC LIMIT 60"
    )
    c = Counter((r["note"].strip().title(), r["category"]) for r in rows)
    out = []
    for (note, cat), _n in c.most_common(4):
        last = next(r["amount"] for r in rows if r["note"].strip().title() == note)
        out.append({"note": note, "category": cat, "amount": r2(last)})
    return out


# ------------------------------------------------------------------ what the AI is allowed to see
# How the app works, so the AI never invents a screen or a button. Plain facts about the app.
APP_HELP = [
    "The weekly plan is worked out from the goal amount and the goal date. It can't be typed in. To change "
    "how much to save each week, change the goal amount or the goal date: You tab, Edit goal.",
    "To put money in the goal fund: Home tab, Add to fund. To take some out: Home tab, Take out.",
    "To log spending: type it in the What's new box on Home (like '12 lunch'), or tap Log spending.",
    "To log money in (paycheck, tips): the What's new box or Money in on Home.",
    "To see where money goes: the Spending tab, which has the monthly review, categories, day by day, and "
    "every entry with search and delete.",
    "To add bank or card statements: Spending tab, Add a statement, then drop CSV files. Bank or card is "
    "worked out for each file, and a file can be removed there too.",
    "To start a new goal or rename this one: You tab.",
    "This coach can only read. It can't save, change or delete anything.",
]


def facts_for_ai(today: date | None = None) -> dict:
    """The fact sheet the AI reads. Every number is worked out here and written as money, so
    the AI has nothing to calculate. INSIGHTS are the most useful true sentences, best first.
    """
    today = today or db.today()
    gs = goal_status(today)
    goal = None
    if gs:
        state = {
            "done": "reached",
            "no_date": "no goal date set",
            "past_deadline": "goal date has passed",
            "on_track": "on track",
            "behind": "behind",
        }[gs["state"]]
        goal = {
            "name": gs["name"],
            "why": gs["why"],
            "goal_amount": money(gs["target"]),
            "saved": money(gs["saved"]),
            "still_to_go": money(gs["to_go"]),
            "percent_saved": f"{gs['percent']}%",
            "goal_date": gs["deadline_text"],
            "status": state,
        }
        wk = gs["week"]
        if wk["plan"]:
            goal["this_week"] = {
                "dates": wk["dates"],
                "plan": money(wk["plan"]),
                "added": money(wk["added"]),
                "left": money(wk["left"]),
            }
        if gs["schedule"] and gs["schedule"]["finished_weeks"]:
            goal["by_now_you_would_want"] = money(gs["schedule"]["expected"])
            if gs["state"] == "behind":
                goal["behind_by"] = money(gs["schedule"]["behind_by"])

    def month_facts(ms: dict) -> dict | str:
        if not ms["count"]:
            return "Nothing logged."
        det = month_details(ms["month"], today)
        out = {
            "month": ms["name"] + (" so far" if ms["is_current"] else ""),
            "spent": money(ms["total"]),
            "purchases": ms["count"],
            "bills": money(det["bills"]),
            "everyday_spending": money(det["everyday"]),
        }
        if ms["money_in"]["count"]:
            out["money_in"] = money(ms["money_in"]["total"])
            out["left_over_after_spending"] = (
                money(ms["left_over"]) if ms["left_over"] >= 0 else None
            )
            if ms["left_over"] < 0:
                out["spent_more_than_came_in_by"] = money(-ms["left_over"])
        else:
            out["money_in"] = "None logged, so what is left over is unknown."
        if ms["refunds"]["count"]:
            out["refunds_already_taken_off"] = money(ms["refunds"]["total"])
        out["by_category"] = [
            {
                "category": c["label"],
                "amount": money(c["amount"]),
                "share": f"{c['share']}%",
                "kind": (
                    "bill (hard to cut)"
                    if not c["everyday"]
                    else "everyday (can be cut)"
                ),
                **(
                    {"mostly": _places_text(det["inside"].get(c["id"], []))}
                    if det["inside"].get(c["id"])
                    else {}
                ),
                **(
                    {"a_quarter_less_each_month_would_free": money(r2(c["amount"] / 4))}
                    if c["everyday"] and c["id"] != "other"
                    else {}
                ),
            }
            for c in ms["categories"][:8]
        ]
        if det["subscriptions"]:
            out["subscriptions"] = _places_text(det["subscriptions"], 8)
        if det["cash"]:
            out["cash_taken_out"] = money(det["cash"])
        if det["interest"]:
            out["credit_card_interest"] = money(det["interest"])
        if ms["transfers_out"]:
            out["moved_to_savings_account"] = money(ms["transfers_out"])
        if ms["card_payments"]:
            out["paid_to_credit_cards_not_counted_as_spending"] = money(
                ms["card_payments"]
            )
        return out

    ms = month_summary(f"{today:%Y-%m}", today)
    prev = month_summary(f"{(today.replace(day=1) - timedelta(days=1)):%Y-%m}", today)
    insights = []
    for m in (ms, prev):
        f = _left_over_fact(m, gs)
        if f:
            insights.append(f"{f['title']}. {f['detail']}")
    # Goal problems first, then what the code found in the month. Things the goal facts already
    # say (this week's plan) or that never help (rent is the biggest bill) are left out.
    urgent = [
        f
        for f in tips(today)
        if f["id"] in ("goal_behind", "goal_past", "no_date", "goal_done")
    ]
    found = [
        f
        for f in review_findings(ms["month"], today)
        if f["id"] not in ("total", "left_over", "top_category")
    ]
    for f in urgent + found:
        insights.append(f"{f['title']}. {f['detail']}")
    return {
        "today": nice(today),
        "goal": goal,
        "insights": insights[:8],
        "this_month": month_facts(ms),
        "last_month": month_facts(prev) if prev["count"] else "Nothing logged.",
        "how_the_app_works": APP_HELP,
    }
