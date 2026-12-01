"""Test sessions: keep a copy of a run, then start the app fresh.

Why this exists
    The prototype is tested over and over. Every time it is cleared for the next test, the
    run that just happened is worth keeping: what was entered, what the AI said, and whether
    its answers were accepted or rejected by the checks. Saved side by side, the sessions show
    whether the app is getting better.

What a session folder holds
    testing/01_2026-11-30_0933_panel-test-1/
      budgetwise.db     the database exactly as it was
      dev_turns.jsonl   every turn, with the prompts and replies (only if the dev log was on)
      summary.md        the same numbers written out to read
      summary.json      the same numbers for a program to read

    testing/README.md   one row per session, newest last, so changes are easy to see

This module only reads the app's data and copies files. It never changes an entry, and the
AI is not involved anywhere in here.
"""

from __future__ import annotations

import json
import re
from collections import Counter
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

from . import db, devlog, engine

ROOT = Path(__file__).resolve().parent.parent
DIR = ROOT / "testing"
TABLES = ("spending", "income", "fund", "imports", "chat", "daily", "goals")
STATE_TEXT = {
    "on_track": "on track",
    "behind": "behind",
    "done": "reached",
    "no_date": "no goal date set",
    "past_deadline": "past the goal date",
}


# ------------------------------------------------------------------ reading the dev log
def read_log(file: Path) -> list[dict]:
    """Every line of a dev log. A damaged line is skipped rather than raising."""
    if not file.is_file():
        return []
    rows = []
    for line in file.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    return rows


AI_KINDS = ("chat", "daily", "review")


def action_stats(rows: list[dict]) -> dict:
    """What the person did, apart from talking to the AI."""
    acts = [r for r in rows if r.get("kind") == "action"]
    by = Counter(r.get("action", "other") for r in acts)
    imports = [r for r in acts if r.get("action") == "import"]
    return {
        "total": len(acts),
        "by_action": dict(by.most_common()),
        "refused": by.get("refused", 0),
        "uploads_ok": sum(
            1
            for r in imports
            if r.get("ok") and not (r.get("result") or {}).get("duplicate_file")
        ),
        "uploads_duplicate": sum(
            1 for r in imports if (r.get("result") or {}).get("duplicate_file")
        ),
        "uploads_failed": sum(1 for r in imports if not r.get("ok")),
    }


def ai_stats(rows: list[dict]) -> dict:
    """Count how the AI did over a whole session.

    turns            one per answer the person saw
    by_kind          chat, daily or review
    answered_by_ai   the model wrote it and every amount passed the grounding check
    fell_back        the model was asked but the calculated text was shown instead
    blocked          stopped by the input guardrail before any model call
    failed           the model errored or timed out
    calls            model calls made
    rejected         calls the grounding check turned down (a wrong or invented amount)
    fixed_on_retry   rejected once, then the next try was accepted
    gave_up          rejected twice, so the calculated text was used
    """
    rows = [r for r in rows if r.get("kind") in AI_KINDS]
    sources = {"ai": 0, "calculated": 0, "guardrail": 0, "guide": 0, "failed": 0}
    kinds: dict[str, int] = {}
    calls = rejected = errors = 0
    seconds: list[float] = []
    for r in rows:
        kinds[r.get("kind", "other")] = kinds.get(r.get("kind", "other"), 0) + 1
        src = r.get("source", "other")
        sources[src] = sources.get(src, 0) + 1
        if isinstance(r.get("seconds"), (int, float)):
            seconds.append(float(r["seconds"]))
        notes = r.get("model_calls") or []
        for note in notes if isinstance(notes, list) else []:
            if not isinstance(note, dict):
                continue
            calls += 1
            if note.get("rejected"):
                rejected += 1
            if note.get("error"):
                errors += 1
    # a turn that was rejected and then accepted shows two calls, the first rejected
    fixed = sum(1 for r in rows if r.get("source") == "ai" and _rejected_in(r) >= 1)
    gave_up = sum(
        1
        for r in rows
        if r.get("source") in ("calculated", "failed") and _rejected_in(r) >= 1
    )
    return {
        "turns": len(rows),
        "by_kind": kinds,
        "answered_by_ai": sources["ai"],
        "fell_back": sources["calculated"],
        "blocked": sources["guardrail"],
        "from_guide": sources["guide"],
        "failed": sources["failed"],
        "calls": calls,
        "rejected": rejected,
        "fixed_on_retry": fixed,
        "gave_up": gave_up,
        "call_errors": errors,
        "seconds_worst": round(max(seconds), 1) if seconds else None,
        "seconds_usual": (
            round(sorted(seconds)[len(seconds) // 2], 1) if seconds else None
        ),
    }


def _rejected_in(row: dict) -> int:
    notes = row.get("model_calls") or []
    return (
        sum(1 for n in notes if isinstance(n, dict) and n.get("rejected"))
        if isinstance(notes, list)
        else 0
    )


# ------------------------------------------------------------------ reading the app's data
def data_stats() -> dict:
    counts = {t: db.one(f"SELECT COUNT(*) n FROM {t}")["n"] for t in TABLES}
    span = (
        db.one(
            "SELECT MIN(date) a, MAX(date) b FROM "
            "(SELECT date FROM spending UNION ALL SELECT date FROM income)"
        )
        or {}
    )
    days = db.one("SELECT COUNT(*) n FROM (SELECT DISTINCT date FROM spending)")["n"]
    total = db.one("SELECT COALESCE(SUM(amount),0) s FROM spending")["s"]
    return {
        "counts": counts,
        "first_entry": span.get("a"),
        "last_entry": span.get("b"),
        "days_with_spending": days,
        "spending_total": engine.r2(total),
    }


def summarize(note: str | None = None) -> dict:
    """Everything worth keeping about the run that is in the app right now."""
    goal = engine.goal_status()
    return {
        "saved_at": datetime.now().isoformat(timespec="seconds"),
        "app_today": db.today().isoformat(),
        "note": (note or "").strip() or None,
        "goal": (
            None
            if not goal
            else {
                "name": goal["name"],
                "target": goal["target"],
                "saved": goal["saved"],
                "percent": goal["percent"],
                "state": goal["state"],
                "deadline": goal["deadline"],
                "week": goal["week"]["number"],
            }
        ),
        "data": data_stats(),
        "ai": ai_stats(log := read_log(devlog.path())),
        "actions": action_stats(log),
        "dev_log_was_on": devlog.enabled(),
    }


def is_empty(summary: dict) -> bool:
    """True when there is nothing worth keeping: no goal, no entries, no AI turns.

    Clearing an app that is already empty should not leave an empty folder behind, which is
    what happens when the app is reset twice in a row or reset by an automated test.
    """
    return (
        not summary["goal"]
        and sum(summary["data"]["counts"].values()) == 0
        and summary["ai"]["turns"] == 0
    )


# ------------------------------------------------------------------ writing a session folder
def _slug(note: str | None) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (note or "").lower()).strip("-")
    return ("_" + s[:28].strip("-")) if s else ""


def _next_number() -> int:
    used = [
        int(m.group(1))
        for d in DIR.glob("*")
        if d.is_dir() and (m := re.match(r"(\d+)_", d.name))
    ]
    return max(used, default=0) + 1


def _copy_db(dest: Path) -> None:
    """Copy the database with SQLite's own backup, so the copy is never half-written."""
    source = sqlite3.connect(db.db_path())
    try:
        out = sqlite3.connect(dest)
        try:
            source.backup(out)
        finally:
            out.close()
    finally:
        source.close()


def snapshot(note: str | None = None, clear: bool = True) -> dict:
    """Save this run under testing/, then (unless clear is off) empty the app for the next test.

    An empty run is not saved: there would be nothing in the folder to read. The app is still
    cleared, so 'saved' in the result says whether a folder was written.
    """
    summary = summarize(note)
    log = devlog.path()
    if is_empty(summary):
        if clear:
            db.reset()
            if log.is_file():
                log.write_text("", encoding="utf-8")
        return {
            **summary,
            "saved": False,
            "cleared": clear,
            "folder": None,
            "number": None,
        }

    DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M")
    number = _next_number()
    folder = DIR / f"{number:02d}_{stamp}{_slug(note)}"
    folder.mkdir()
    summary["number"] = number
    summary["folder"] = folder.name

    _copy_db(folder / "budgetwise.db")
    if log.is_file():
        shutil.copy2(log, folder / "dev_turns.jsonl")
    (folder / "summary.json").write_text(
        json.dumps(summary, indent=2, default=str), encoding="utf-8"
    )
    (folder / "summary.md").write_text(summary_markdown(summary), encoding="utf-8")

    if clear:
        db.reset()
        if log.is_file():
            log.write_text("", encoding="utf-8")
    summary["cleared"] = clear
    summary["saved"] = True
    write_history()
    return summary


# ------------------------------------------------------------------ reading sessions back
def sessions() -> list[dict]:
    """Every saved session, oldest first."""
    out = []
    for folder in sorted(p for p in DIR.glob("*") if p.is_dir()):
        file = folder / "summary.json"
        if not file.is_file():
            continue
        try:
            s = json.loads(file.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        s["folder"] = folder.name
        s.setdefault(
            "number", int(m.group(1)) if (m := re.match(r"(\d+)_", folder.name)) else 0
        )
        out.append(s)
    return sorted(out, key=lambda s: s.get("number", 0))


# ------------------------------------------------------------------ writing it out to read
def summary_markdown(s: dict) -> str:
    g, d, a = s.get("goal"), s["data"], s["ai"]
    at = datetime.fromisoformat(s["saved_at"])
    when = at.strftime("%d %b %Y, ") + at.strftime("%I:%M %p").lstrip("0").lower()
    lines = [f"# Test session {s.get('number', '')} — {when}".rstrip(), ""]
    if s.get("note"):
        lines += [f"Note: {s['note']}", ""]
    lines += ["## What was in the app", ""]
    if g:
        lines.append(
            f"- Goal: {g['name']} — {engine.money(g['saved'])} saved of "
            f"{engine.money(g['target'])} ({g['percent']}%), {STATE_TEXT.get(g['state'], g['state'])}, "
            f"in week {g['week']}"
        )
    else:
        lines.append("- No goal was set up.")
    c = d["counts"]
    lines.append(
        f"- Purchases: {c['spending']} · Money in: {c['income']} · "
        f"Fund moves: {c['fund']} · Statements uploaded: {c['imports']}"
    )
    lines.append(
        f"- Spending entered: {engine.money(d['spending_total'])} "
        f"over {d['days_with_spending']} days"
    )
    if d["first_entry"]:
        lines.append(f"- Entries run from {d['first_entry']} to {d['last_entry']}")
    lines.append(f"- The app's today was {s['app_today']}")

    lines += ["", "## How the AI did", ""]
    if not s.get("dev_log_was_on"):
        lines.append(
            "The developer log was off for this run, so there are no AI numbers. "
            "Set BUDGETWISE_DEVLOG=1 before the next test to record them."
        )
    elif a["turns"] == 0:
        lines.append("The developer log was on, but no AI turn happened in this run.")
    else:
        kinds = " · ".join(f"{n} {k}" for k, n in sorted(a["by_kind"].items()))
        lines.append(f"- {a['turns']} turns in all: {kinds}")
        lines.append(
            f"- Written by the AI: {a['answered_by_ai']} · "
            f"Calculated text shown instead: {a['fell_back']} · "
            f"Answered from the guide: {a['from_guide']} · "
            f"Blocked before the model: {a['blocked']} · Model failed: {a['failed']}"
        )
        lines.append(
            f"- Model calls: {a['calls']} · "
            f"Turned down for an amount that wasn't in the facts: {a['rejected']} "
            f"({a['fixed_on_retry']} fixed on the retry, {a['gave_up']} gave up)"
        )
        if a["call_errors"]:
            lines.append(f"- Calls that errored or timed out: {a['call_errors']}")
        if a["seconds_worst"] is not None:
            lines.append(
                f"- Usual answer: {a['seconds_usual']} seconds · "
                f"Slowest: {a['seconds_worst']} seconds"
            )

    acts = s.get("actions")
    if acts and acts["total"]:
        lines += ["", "## What you did", ""]
        lines.append(
            "- "
            + " · ".join(
                f"{n} {k.replace('_', ' ')}" for k, n in acts["by_action"].items()
            )
        )
        lines.append(
            f"- Files uploaded: {acts['uploads_ok']} added, {acts['uploads_duplicate']} already there, "
            f"{acts['uploads_failed']} couldn't be read"
        )
        if acts["refused"]:
            lines.append(
                f"- The app turned down {acts['refused']} things (see the 'refused' lines in "
                "dev_turns.jsonl for what and why)"
            )

    lines += [
        "",
        "## Files kept here",
        "",
        "- `budgetwise.db` — the database exactly as it was. To look at it, run the app with",
        "  `BUDGETWISE_DB` pointed at this file.",
        "- `dev_turns.jsonl` — one line per turn: what was typed, what was sent to the model,",
        "  what it said, and whether the checks accepted it.",
        "- `summary.json` — these same numbers for a program to read.",
        "",
    ]
    return "\n".join(lines)


HEAD = [
    "#",
    "When",
    "Note",
    "Purchases",
    "Fund moves",
    "AI turns",
    "AI wrote it",
    "Fell back",
    "Amounts turned down",
    "Gave up",
    "Slowest",
]


def _row(s: dict) -> list[str]:
    a, c = s["ai"], s["data"]["counts"]
    when = datetime.fromisoformat(s["saved_at"]).strftime("%d %b %H:%M")
    off = not s.get("dev_log_was_on")
    return [
        str(s.get("number", "")),
        when,
        s.get("note") or "—",
        str(c["spending"]),
        str(c["fund"]),
        "log was off" if off else str(a["turns"]),
        "—" if off else str(a["answered_by_ai"]),
        "—" if off else str(a["fell_back"]),
        "—" if off else str(a["rejected"]),
        "—" if off else str(a["gave_up"]),
        "—" if off or a["seconds_worst"] is None else f"{a['seconds_worst']}s",
    ]


def history_markdown(rows: list[dict] | None = None) -> str:
    rows = sessions() if rows is None else rows
    out = [
        "# Test sessions",
        "",
        "Every time the app is cleared for a new test, the run that just finished is saved in",
        "a folder here. Oldest first, so reading down the table shows what changed.",
        "",
        "Three columns say whether the AI is getting better:",
        "",
        "- **Fell back** — the AI was asked but its answer wasn't used, so the calculated text",
        "  was shown. Lower is better.",
        "- **Amounts turned down** — model calls rejected for writing a dollar amount that",
        "  wasn't in the facts. Lower is better.",
        "- **Gave up** — turned down twice in a row. This should be 0.",
        "",
        "The app was never wrong about money in any of these runs: a rejected amount is caught",
        "before it reaches the screen, which is why the first two columns can be above 0 and the",
        "numbers on screen were still right.",
        "",
    ]
    if not rows:
        out += [
            "No sessions saved yet. Run `python reset.py` after a test to save one.",
            "",
        ]
        return "\n".join(out)
    out += ["| " + " | ".join(HEAD) + " |", "|" + "|".join(["---"] * len(HEAD)) + "|"]
    out += ["| " + " | ".join(_row(s)) + " |" for s in rows]
    out += [
        "",
        f"{len(rows)} session{'' if len(rows) == 1 else 's'} saved. "
        "Each folder has a `summary.md` with more detail.",
        "",
    ]
    return "\n".join(out)


def write_history() -> Path:
    DIR.mkdir(parents=True, exist_ok=True)
    file = DIR / "README.md"
    file.write_text(history_markdown(), encoding="utf-8")
    return file
