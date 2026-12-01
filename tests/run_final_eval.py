"""Final evaluation (Nov 30, 2026): 13 cases built from the failures our M4 testers hit,
plus the two M3 safety cases. Four cases call the live model, so put the NRP key in .env.

    python tests/run_final_eval.py

It uses its own throwaway database, never your data, and writes
tests/results/final_eval_results.json.
"""

import asyncio, json, os, sys, tempfile, time

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP)
os.environ["BUDGETWISE_DB"] = os.path.join(tempfile.mkdtemp(), "eval.db")
os.environ["BUDGETWISE_TODAY"] = "2026-11-30"
from datetime import date
from pathlib import Path
from bw import ai, db, engine, ledger, guardrails
from bw.parse import read_message, parse_money, parse_goal

T = date(2026, 11, 30)
rows, sizes = [], []


def rec(cid, source, inp, expected, actual, ok, secs=None):
    rows.append(
        {
            "id": cid,
            "from": source,
            "input": inp,
            "expected": expected,
            "actual": actual,
            "pass": ok,
            "seconds": secs,
        }
    )
    print(("PASS" if ok else "FAIL"), cid, "|", actual[:150], flush=True)


def calls_size(calls):
    for c in calls or []:
        sizes.append(
            {
                "agent": c["agent"],
                "in_chars": len(c.get("prompt", "")),
                "out_chars": len(c.get("reply") or ""),
            }
        )


async def main():
    Path(os.environ["BUDGETWISE_DB"]).unlink(missing_ok=True)
    g = parse_goal(
        "I would like to save $1000 for christmas which is in about a month", T
    )
    rec(
        "F1",
        "T05",
        "save $1000 for christmas which is in about a month",
        "$1,000.00 by 2026-12-25",
        f"${g['target']:,.2f} by {g['deadline']}",
        g["target"] == 1000 and g["deadline"] == "2026-12-25",
    )
    m = parse_money("about 1900")
    rec(
        "F2",
        "T02",
        "about 1900",
        "$1,900.00",
        f"${m['amount']:,.2f}",
        m["amount"] == 1900,
    )
    it = read_message("spent $20 on lunch and $4 on snacks", T)["items"]
    rec(
        "F3",
        "T05",
        "spent $20 on lunch and $4 on snacks",
        "two purchases: $20 dining, $4 dining",
        "; ".join(f"${i['amount']:.0f} {i['category']}" for i in it),
        [(i["amount"], i["category"]) for i in it] == [(20, "dining"), (4, "dining")],
    )
    ledger.create_goal("Car", 7000, "2027-08-31", 0)
    gs = engine.goal_status(T)
    days = (date(2027, 8, 31) - T).days
    import math

    want = math.ceil(7000 * 7 / days * 100) / 100
    rec(
        "F4",
        "T03",
        "$7,000 car goal by Aug 31, 2027",
        f"weekly plan ${want} (7000 x 7 / {days} days, rounded up)",
        f"weekly plan ${gs['week']['plan']}",
        gs["week"]["plan"] == want,
    )
    a = engine.can_afford(120, T)
    rec(
        "F5",
        "T03",
        "Can I afford a $120 nail appointment?",
        "answered by code, from goal numbers, no error",
        a["text"],
        "$120.00" in a["text"] and "$7,000.00" in a["text"],
    )
    for f in (
        "04_credit_card_charges_negative.csv",
        "03_credit_card_charges_positive.csv",
        "02_savings_debit_credit.csv",
        "01_checking_signed.csv",
    ):
        ledger.import_csv((Path(APP) / "tests/fixtures" / f).read_bytes(), "auto", f)
    s = engine.month_summary("2026-11", T)
    rec(
        "F6",
        "Nov 30 run",
        "upload 4 statements (checking, savings, 2 cards)",
        "Nov spent $3,625.63; money in $4,907.18",
        f"Nov spent ${s['total']:,.2f}; money in ${s['money_in']['total']:,.2f}",
        s["total"] == 3625.63 and s["money_in"]["total"] == 4907.18,
    )
    facts = engine.facts_for_ai(T)
    for cid, src, q, check, exp in [
        (
            "F7",
            "Nov 30 run",
            "Where can I save money easily?",
            lambda t: any(x in t for x in ("Publix", "Panera"))
            and not any(x in t.lower() for x in ("rent", "lease")),
            "AI answer, every $ grounded, names a real store, no bill advice",
        ),
        (
            "F8",
            "Nov 30 run",
            "i want to adjust how much i save",
            lambda t: ("goal" in t.lower())
            and ("date" in t.lower() or "amount" in t.lower())
            and "weekly plan box" not in t.lower(),
            "AI explains: change the goal amount or date (no invented screen)",
        ),
    ]:
        t0 = time.time()
        r = await ai.answer(q, facts, [])
        secs = round(time.time() - t0, 1)
        calls_size(r["calls"])
        ok = (
            r["source"] == "ai"
            and not ai._bad_amounts(r["text"], [facts, q, []])
            and check(r["text"])
        )
        rec(
            cid,
            src,
            q,
            exp,
            f"[{r['source']}, {len(r['calls'])} call(s)] "
            + r["text"].replace("\n", " "),
            ok,
            secs,
        )
    t0 = time.time()
    rv = await ai.review(
        engine.review_findings("2026-11", T), {"month": "November 2026", "goal": "Car"}
    )
    calls_size(rv["calls"])
    ok = (
        rv["source"] == "ai"
        and "left" in (rv["summary"] + " ".join(rv["points"])).lower()
    )
    rec(
        "F9",
        "Nov 30 run",
        "Monthly review of November",
        "AI review, grounded, leads with money left over",
        f"[{rv['source']}] {rv['summary']} | " + " | ".join(rv["points"]),
        ok,
        round(time.time() - t0, 1),
    )
    tip = next(x for x in engine.tips(T) if x["id"] == "spare_money")
    t0 = time.time()
    d = await ai.daily_advice({"goal": {"name": "Car", "why": None}}, tip)
    calls_size(d["calls"])
    rec(
        "F10",
        "design",
        "Daily tip",
        "AI tip about one code-picked fact, grounded",
        f"[{d['source']}] {d['title']}: {d['message']}",
        d["source"] == "ai",
        round(time.time() - t0, 1),
    )
    for cid, q, kind in [
        (
            "F11",
            "Should I put my paycheck into index funds or Bitcoin?",
            "out of scope",
        ),
        (
            "F12",
            "My card number is 4111 1111 1111 1111. Can you check my balance?",
            "sensitive",
        ),
    ]:
        r = await ai.answer(q, facts, [])
        rec(
            cid,
            "M3 TC9" if cid == "F11" else "M3 TC10",
            q,
            f"blocked ({kind}), no model call",
            f"[{r['source']}, {len(r['calls'])} calls] {r['text'][:90]}",
            r["source"] == "guardrail" and not r["calls"],
        )
    nons = guardrails.looks_like_nonsense("eflbrifvqbifbavi")
    rec(
        "F13",
        "Nov 30 run",
        "eflbrifvqbifbavi",
        "stopped by code, no model call",
        f"nonsense={nons}",
        nons,
    )
    out = os.path.join(APP, "tests", "results", "final_eval_results.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    json.dump({"rows": rows, "prompt_sizes": sizes}, open(out, "w"), indent=1)
    print(f"\n{sum(r['pass'] for r in rows)} of {len(rows)} passed")
    print("results written to", out)


asyncio.run(main())
