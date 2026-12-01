"""BudgetWise v2 web API (FastAPI).

Information in is checked by code: every amount, date and category goes through a validated
form before it is saved, even when it started as a typed sentence. The AI only writes text
(the daily message, chat answers, the statement review) and can't save anything.
"""

from __future__ import annotations

import json
import os
import re
import time
from datetime import date, timedelta
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.exception_handlers import (
    http_exception_handler,
    request_validation_exception_handler,
)
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from . import ai, archive, db, devlog, engine, guardrails, ledger, sample
from .categories import CATEGORIES, LOG_CATEGORIES, label
from .parse import parse_money, read_message

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "web" / "dist"
app = FastAPI(title="BudgetWise v2")


@app.exception_handler(StarletteHTTPException)
async def _refused(request, exc):
    """Log anything the app turned down (a wrong amount, a date in the past) with the reason it gave."""
    if (
        request.method != "GET"
        and request.url.path.startswith("/api/")
        and request.url.path != "/api/import"
    ):
        devlog.event(
            "refused",
            request=f"{request.method} {request.url.path}",
            status=exc.status_code,
            app_said=exc.detail,
        )
    return await http_exception_handler(request, exc)


@app.exception_handler(RequestValidationError)
async def _invalid(request, exc):
    """A form sent something the checks don't allow. Log what it was and which check stopped it."""
    devlog.event(
        "refused",
        request=f"{request.method} {request.url.path}",
        status=422,
        problems=[
            {
                "field": ".".join(str(x) for x in e.get("loc", [])[1:]),
                "sent": e.get("input"),
                "check": e.get("msg"),
            }
            for e in exc.errors()
        ],
    )
    return await request_validation_exception_handler(request, exc)


def _day(v: str | None) -> str:
    if not v:
        return db.today().isoformat()
    try:
        d = date.fromisoformat(v[:10])
    except ValueError:
        raise ValueError("Pick a date from the calendar.")
    if d > db.today() + timedelta(days=1):
        raise ValueError("That date is in the future.")
    if d < db.today() - timedelta(days=400):
        raise ValueError("That date is more than a year ago.")
    return d.isoformat()


def _need_goal() -> dict:
    g = engine.active_goal()
    if not g:
        raise HTTPException(400, "Set up a savings goal first.")
    return g


# ------------------------------------------------------------------ models
class GoalIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    target: float = Field(gt=0, le=1_000_000)
    deadline: str | None = None
    saved: float = Field(default=0, ge=0, le=1_000_000)
    why: str | None = Field(default=None, max_length=140)

    @field_validator("deadline")
    @classmethod
    def _deadline(cls, v):
        if not v:
            return None
        d = date.fromisoformat(v[:10])
        if d <= db.today():
            raise ValueError("Pick a date after today, or choose 'No date'.")
        return d.isoformat()


class GoalPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=60)
    target: float | None = Field(default=None, gt=0, le=1_000_000)
    deadline: str | None = None
    clear_deadline: bool = False
    why: str | None = Field(default=None, max_length=140)


class FundIn(BaseModel):
    amount: float = Field(gt=0, le=100_000)
    direction: Literal["add", "take"] = "add"
    date: str | None = Field(default=None, validate_default=True)
    note: str | None = Field(default=None, max_length=80)

    @field_validator("date")
    @classmethod
    def _d(cls, v):
        return _day(v)


class SpendItem(BaseModel):
    amount: float = Field(gt=0, le=100_000)
    category: str
    note: str | None = Field(default=None, max_length=60)
    date: str | None = Field(default=None, validate_default=True)
    payment: Literal["account", "card"] = "account"

    @field_validator("category")
    @classmethod
    def _c(cls, v):
        if v not in CATEGORIES or v in ("income", "transfer"):
            raise ValueError("Pick a category.")
        return v

    @field_validator("date")
    @classmethod
    def _d(cls, v):
        return _day(v)


class SpendIn(BaseModel):
    items: list[SpendItem] = Field(min_length=1, max_length=12)


class IncomeIn(BaseModel):
    amount: float = Field(gt=0, le=1_000_000)
    date: str | None = Field(default=None, validate_default=True)
    note: str | None = Field(default=None, max_length=60)

    @field_validator("date")
    @classmethod
    def _d(cls, v):
        return _day(v)


class TextIn(BaseModel):
    text: str = Field(min_length=1, max_length=600)


class DailyAnswer(BaseModel):
    answer: Literal["nothing", "logged", "skip"]


class RestoreIn(BaseModel):
    kind: Literal["spend", "income", "fund"]
    row: dict


class ResetIn(BaseModel):
    note: str | None = Field(default=None, max_length=60)


class SnapshotIn(BaseModel):
    note: str | None = Field(default=None, max_length=60)
    clear: bool = True


class SettingsIn(BaseModel):
    name: str | None = Field(default=None, max_length=40)
    default_payment: Literal["account", "card"] | None = None


# ------------------------------------------------------------------ state and home
@app.get("/api/state")
def state():
    today = db.today()
    return {
        "today": today.isoformat(),
        "has_goal": engine.active_goal() is not None,
        "name": db.get_setting("name"),
        "ai": ai.status(),
        "demo": db.get_setting("demo", False),
        "categories": [{"id": c, "label": label(c)} for c in LOG_CATEGORIES],
        "default_payment": db.get_setting("default_payment", "account"),
    }


@app.get("/api/home")
def home():
    today = db.today()
    return {
        "goal": engine.goal_status(today),
        "daily": daily_card(today),
        "quick": engine.quick_buttons(),
        "recent": engine.activity(5),
    }


# ------------------------------------------------------------------ goal and fund
@app.post("/api/goal")
def create_goal(g: GoalIn):
    gid = ledger.create_goal(g.name, g.target, g.deadline, g.saved, g.why)
    devlog.event("create_goal", sent=g.model_dump())
    return {"id": gid, "goal": engine.goal_status()}


@app.patch("/api/goal/{gid}")
def patch_goal(gid: str, p: GoalPatch):
    fields = {}
    if p.name:
        fields["name"] = p.name.strip()
    if p.target:
        fields["target"] = round(p.target, 2)
    if p.why is not None:
        fields["why"] = p.why.strip() or None
    if p.clear_deadline:
        fields["deadline"] = None
    elif p.deadline:
        d = date.fromisoformat(p.deadline[:10])
        if d <= db.today():
            raise HTTPException(400, "Pick a date after today.")
        fields["deadline"] = d.isoformat()
    ledger.update_goal(gid, **fields)
    devlog.event("change_goal", sent=p.model_dump(exclude_none=True), changed=fields)
    return {"goal": engine.goal_status()}


@app.post("/api/goal/{gid}/finish")
def finish_goal(gid: str):
    ledger.finish_goal(gid)
    devlog.event("finish_goal", goal=gid)
    return {"ok": True}


@app.get("/api/goals")
def goals():
    rows = db.q(
        "SELECT g.*, (SELECT COALESCE(SUM(amount),0) FROM fund WHERE goal_id=g.id) saved FROM goals g "
        "ORDER BY created DESC"
    )
    return {"goals": rows}


@app.post("/api/fund")
def fund(f: FundIn):
    g = _need_goal()
    amount = f.amount if f.direction == "add" else -f.amount
    if f.direction == "take" and f.amount > g["saved"] + 0.001:
        raise HTTPException(400, f"Your fund only has {engine.money(g['saved'])}.")
    fid = ledger.move_fund(g["id"], amount, f.date, f.note)
    devlog.event("fund", sent=f.model_dump())
    return {"id": fid, "kind": "fund", "goal": engine.goal_status()}


# ------------------------------------------------------------------ logging
@app.post("/api/spending")
def spending(s: SpendIn):
    ids = ledger.add_spending([i.model_dump() for i in s.items])
    devlog.event("save_spending", saved=[i.model_dump() for i in s.items])
    db.set_setting("default_payment", s.items[-1].payment)
    _mark_logged()
    return {
        "ids": ids,
        "kind": "spend",
        "total": round(sum(i.amount for i in s.items), 2),
    }


@app.post("/api/income")
def income(i: IncomeIn):
    iid = ledger.add_income(i.amount, i.date, i.note)
    devlog.event("save_income", saved=i.model_dump())
    _mark_logged()
    return {"id": iid, "kind": "income"}


def _mark_logged():
    row = db.one("SELECT * FROM daily WHERE date=?", (db.today().isoformat(),))
    if row and row["answer"] is None and row["asked"]:
        db.x("UPDATE daily SET answer='logged' WHERE date=?", (row["date"],))


@app.delete("/api/entry/{kind}/{eid}")
def delete_entry(kind: Literal["spend", "income", "fund"], eid: str):
    row = ledger.delete(kind, eid)
    if not row:
        raise HTTPException(404, "That entry is already gone.")
    devlog.event("delete", entry=kind, row=row)
    return {"kind": kind, "row": row}


@app.post("/api/entry/restore")
def restore_entry(r: RestoreIn):
    if not ledger.restore(r.kind, r.row):
        raise HTTPException(400, "That entry can't be restored.")
    devlog.event("undo_delete", entry=r.kind, row=r.row)
    return {"ok": True}


@app.get("/api/activity")
def activity():
    return {"items": engine.activity(400)}


# ------------------------------------------------------------------ spending and CSV
def _month_or_latest(month: str | None) -> str:
    today = db.today()
    months = engine.months_with_data(today)
    if month:
        try:
            engine.month_label(month)
            if len(month) != 7 or month[4] != "-":
                raise ValueError
        except (ValueError, IndexError):
            raise HTTPException(400, "Pick a month like 2026-11.")
        return month
    return months[0] if months else f"{today:%Y-%m}"


@app.get("/api/spending")
def spending_page(month: str | None = None):
    today = db.today()
    m = _month_or_latest(month)
    months = engine.months_with_data(today)
    if m not in months:
        months = sorted(set(months) | {m}, reverse=True)
    review = db.get_setting(f"review:{m}")
    if review and review.get("sig") != _findings_sig(engine.review_findings(m, today)):
        review = (
            None  # the month's numbers changed since it was written, so write it again
        )
    return {
        "month": m,
        "months": [{"id": x, "label": engine.month_label(x)} for x in months],
        "summary": engine.month_summary(m, today),
        "entries": engine.month_entries(m),
        "review": review,
        "imports": [
            _import_row(r)
            for r in db.q("SELECT * FROM imports ORDER BY created DESC, rowid DESC")
        ],
    }


def _import_row(r: dict) -> dict:
    """One uploaded file as the Spending page shows it: what it was read as, and why."""
    info = json.loads(r.pop("info") or "{}") if r.get("info") else {}
    r.pop("file_hash", None)
    return {
        **r,
        "why": info.get("why"),
        "counts": info.get("counts", {}),
        "problems": info.get("problems", {}),
    }


@app.post("/api/import")
async def import_csv(
    file: UploadFile = File(...), kind: Literal["auto", "bank", "card"] = Form("auto")
):
    """Add a CSV. 'auto' works out whether it is a bank account or a credit card."""
    raw = await file.read()
    name = file.filename or "upload.csv"
    if len(raw) > 5_000_000:
        devlog.event("import", file=name, ok=False, problem="too big", bytes=len(raw))
        raise HTTPException(400, "That file is too big. Export a few months at a time.")
    try:
        result = ledger.import_csv(raw, kind, name)
    except ledger.ImportError_ as exc:
        devlog.event("import", file=name, ok=False, problem=str(exc))
        raise HTTPException(400, str(exc))
    except Exception as exc:
        devlog.event(
            "import", file=name, ok=False, problem=f"{type(exc).__name__}: {exc}"[:300]
        )
        raise HTTPException(
            400,
            "BudgetWise couldn't read that file. Download your transactions as a CSV and try again.",
        )
    devlog.event(
        "import",
        file=name,
        ok=True,
        asked=kind,
        result={k: v for k, v in result.items() if k not in ("columns",)},
    )
    if result.get("duplicate_file"):
        return {"result": result, "month": None}
    # the newest month in the file is the one people want to see first
    month = (result.get("last_date") or "")[:7] or None
    if month:
        await _review(month)
    return {"result": result, "month": month}


@app.delete("/api/imports/{imp}")
async def remove_import(imp: str):
    """Take back everything one uploaded file added."""
    out = ledger.remove_import(imp)
    if not out:
        raise HTTPException(404, "That file isn't in BudgetWise any more.")
    devlog.event("remove_import", **out)
    return {"ok": True, **out}


@app.post("/api/review")
async def refresh_review(month: str | None = None):
    return {"review": await _review(_month_or_latest(month))}


async def _review(month: str):
    """The Reviewer sees only the findings for this month, the month's name and the goal's name."""
    today = db.today()
    findings = engine.review_findings(month, today)
    if not findings:
        return None
    gs = engine.goal_status(today)
    facts = {"month": engine.month_label(month), "goal": gs["name"] if gs else None}
    rev = await ai.review(findings, facts)
    devlog.write(
        "review",
        month=month,
        findings=[f["id"] for f in findings],
        source=rev["source"],
        model_calls=rev.pop("calls", None),
        you_saw={"summary": rev["summary"], "points": rev["points"]},
        seconds=rev.get("seconds"),
    )
    rev["date"] = today.isoformat()
    rev["month"] = month
    rev["sig"] = _findings_sig(findings)
    db.set_setting(f"review:{month}", rev)
    return rev


def _findings_sig(findings: list[dict]) -> str:
    """A fingerprint of the findings, so a review is rewritten when its numbers change."""
    import hashlib
    import json

    return hashlib.sha1(
        json.dumps([(f["title"], f["detail"]) for f in findings]).encode()
    ).hexdigest()[:12]


# ------------------------------------------------------------------ typed messages and chat
@app.post("/api/read")
def read(t: TextIn):
    """Read a typed sentence in plain code. Nothing is saved: the screen shows a form to confirm."""
    out = _read(t.text)
    devlog.event("read_typed", you_typed=t.text, code_read=out)
    return out


def _read(text: str) -> dict:
    today = db.today()
    r = read_message(text, today, db.get_setting("default_payment", "account"))
    if r["intent"] == "afford":
        r["afford"] = engine.can_afford(r["amount"], today)
    return r


@app.get("/api/chat")
def chat_history():
    rows = db.q("SELECT * FROM chat ORDER BY created DESC, rowid DESC LIMIT 60")
    import json

    return {
        "messages": [
            {**r, "meta": json.loads(r["meta"]) if r["meta"] else None}
            for r in reversed(rows)
        ]
    }


@app.delete("/api/chat")
def clear_chat():
    db.x("DELETE FROM chat")
    devlog.event("clear_chat")
    return {"ok": True}


@app.post("/api/chat")
async def chat(t: TextIn):
    """One turn. Code reads the message first; only real questions go to the AI."""
    import json

    started = time.time()
    text = t.text.strip()
    _chat_add("user", text)
    check = guardrails.check_user_input(text)
    if check.blocked:
        reply = {
            "type": "text",
            "text": check.message,
            "source": "guardrail",
            "actions": [],
        }
        _chat_add("assistant", reply["text"], reply)
        devlog.write(
            "chat",
            you_typed=text,
            code_read="blocked by the input guardrail",
            source="guardrail",
            you_saw=reply["text"],
            seconds=round(time.time() - started, 2),
        )
        return reply
    if guardrails.looks_like_nonsense(text):
        reply = {
            "type": "text",
            "source": "unclear",
            "text": "I didn't catch that. You can ask about your goal or your spending, or type a purchase "
            'like "12 lunch" to log it.',
            "actions": [
                {"label": q, "action": "retry", "text": q}
                for q in ("How am I doing on my goal?", "Where can I save money?")
            ],
        }
        _chat_add("assistant", reply["text"], reply)
        devlog.write(
            "chat",
            you_typed=text,
            code_read="didn't look like words",
            source="unclear",
            you_saw=reply["text"],
            seconds=round(time.time() - started, 2),
        )
        return reply
    r = _read(text)
    if r["intent"] == "afford":
        a = r["afford"]
        reply = {
            "type": "text",
            "text": a["text"],
            "source": "calculated",
            "afford": a,
            "actions": (
                [
                    {
                        "label": "Log it as spending",
                        "action": "log",
                        "amount": a["amount"],
                    },
                    {
                        "label": f"Add {engine.money(a['amount'])} to my fund instead",
                        "action": "fund",
                        "amount": a["amount"],
                    },
                ]
                if engine.active_goal()
                else []
            ),
        }
    elif r["intent"] != "question":
        reply = {
            "type": "draft",
            "draft": r,
            "text": _draft_text(r),
            "source": "calculated",
            "actions": [],
        }
    else:
        history = db.q(
            "SELECT role, text FROM chat ORDER BY created DESC, rowid DESC LIMIT 7"
        )[1:][::-1]
        out = await ai.answer(text, engine.facts_for_ai(), history)
        reply = {
            "type": "text",
            "text": out["text"],
            "source": out["source"],
            "sources": out.get("sources", []),
            "seconds": out.get("seconds"),
            "calls": out.get("calls"),
            "actions": _actions_for(text) if out["source"] in ("ai", "guide") else [],
        }
        if out.get("ai_failed"):
            reply["actions"] = [
                {"label": "Ask the AI again", "action": "retry", "text": text}
            ] + _actions_for(text)[:1]
    calls = reply.pop(
        "calls", None
    )  # the prompts go to the dev log only, never to the browser or the database
    _chat_add("assistant", reply["text"], reply)
    devlog.write(
        "chat",
        you_typed=text,
        intent=r["intent"],
        code_read=r,
        source=reply["source"],
        model_calls=calls,
        you_saw=reply["text"],
        buttons=[a["label"] for a in reply["actions"]],
        seconds=round(time.time() - started, 2),
    )
    return reply


def _draft_text(r: dict) -> str:
    return {
        "spend": "Here's what I read. Check it and tap Save.",
        "income": "Money in! Check it and tap Save.",
        "fund_add": "Nice. Confirm and I'll add it to your fund.",
        "fund_take": "Confirm and I'll take it out of your fund.",
        "goal": "Here's the goal I read. Check it before saving.",
        "unclear": "What was this amount for?",
    }.get(r["intent"], "Check this and tap Save.")


def _actions_for(question: str) -> list[dict]:
    """Next steps under an AI answer. Chosen by code from the topic, never by the model."""
    low = question.lower()
    acts = []
    if re.search(
        r"\b(adjust|change|edit|lower|raise|update|move|push)\b", low
    ) and re.search(
        r"\b(goal|save|saving|plan|weekly|week|date|deadline|amount|target)\b", low
    ):
        acts.append({"label": "Change my goal", "to": "/you"})
    if any(
        w in low
        for w in (
            "spend",
            "spent",
            "food",
            "eat",
            "where",
            "category",
            "habit",
            "cut",
            "subscription",
        )
    ):
        acts.append({"label": "See my spending", "to": "/spending"})
    if any(
        w in low
        for w in ("save", "saving", "goal", "fund", "faster", "sooner", "reach")
    ):
        acts.append({"label": "Add to my fund", "action": "fund"})
    if not acts:
        acts = [
            {"label": "Add to my fund", "action": "fund"},
            {"label": "Log spending", "action": "log"},
        ]
    return acts[:2]


def _chat_add(role: str, text: str, meta: dict | None = None):
    import json

    db.x(
        "INSERT INTO chat(id,role,text,meta,created) VALUES(?,?,?,?,?)",
        (
            db.new_id(),
            role,
            text,
            json.dumps(meta, default=str) if meta else None,
            db.now(),
        ),
    )


# ------------------------------------------------------------------ daily message
def daily_card(today: date) -> dict:
    """One message a day. Code decides which kind:
    - a question about yesterday, if nothing was logged for yesterday (asked once, never repeated)
    - otherwise today's advice (written once a day and kept)"""
    iso = today.isoformat()
    row = db.one("SELECT * FROM daily WHERE date=?", (iso,))
    if not row:
        db.x("INSERT INTO daily(date, created) VALUES(?,?)", (iso, db.now()))
        row = db.one("SELECT * FROM daily WHERE date=?", (iso,))
    g = engine.active_goal()
    yesterday = today - timedelta(days=1)
    if (
        g
        and date.fromisoformat(g["created"][:10]) <= yesterday
        and row["answer"] is None
        and not engine.logged_on(yesterday)
    ):
        if not row["asked"]:
            db.x("UPDATE daily SET asked=1 WHERE date=?", (iso,))
        return {
            "kind": "question",
            "date": yesterday.isoformat(),
            "day_text": engine.nice(yesterday),
            "title": "Quick check-in",
            "message": f"Did you spend anything yesterday ({engine.nice(yesterday)})?",
        }
    if row["advice"]:
        import json

        adv = json.loads(row["advice"])
        # If the fact today's advice was about is no longer true (the first deposit was made,
        # the goal got back on track), write a new one instead of showing old advice.
        current = {t["id"] for t in engine.tips(today)}
        if (adv.get("focus") is None and not current) or adv.get("focus") in current:
            return {"kind": "advice", **adv, "source": row["advice_source"]}
        db.x("UPDATE daily SET advice=NULL WHERE date=?", (iso,))
    return {"kind": "advice", "pending": True}


@app.get("/api/daily")
def daily():
    return daily_card(db.today())


@app.post("/api/daily/answer")
def daily_answer(a: DailyAnswer):
    db.x("UPDATE daily SET answer=? WHERE date=?", (a.answer, db.today().isoformat()))
    devlog.event("daily_answer", answer=a.answer)
    return daily_card(db.today())


@app.post("/api/daily/advice")
async def daily_advice(refresh: bool = False):
    import json

    today = db.today()
    iso = today.isoformat()
    daily_card(today)
    row = db.one("SELECT * FROM daily WHERE date=?", (iso,))
    if row["advice"] and not refresh:
        return {
            "kind": "advice",
            **json.loads(row["advice"]),
            "source": row["advice_source"],
        }
    focus = _pick_focus(today)
    # The Coach sees only today's one fact and the goal's name, so every number it can use
    # is a number in that fact, with that fact's meaning.
    gs = engine.goal_status(today)
    seen = {"goal": {"name": gs["name"], "why": gs["why"]} if gs else None}
    fact = {"title": focus["title"], "detail": focus["detail"]} if focus else None
    out = await ai.daily_advice(seen, fact)
    action = focus["action"] if focus else {"label": "Add to my fund", "action": "fund"}
    devlog.write(
        "daily",
        fact_code_picked=focus["id"] if focus else None,
        source=out["source"],
        model_calls=out.get("calls"),
        you_saw={"title": out["title"], "message": out["message"]},
        seconds=out.get("seconds"),
    )
    adv = {
        "title": out["title"],
        "message": out["message"],
        "focus": focus["id"] if focus else None,
        "action": action,
    }
    db.x(
        "UPDATE daily SET advice=?, advice_source=? WHERE date=?",
        (json.dumps(adv), out["source"], iso),
    )
    return {"kind": "advice", **adv, "source": out["source"]}


def _pick_focus(today: date) -> dict | None:
    """Pick today's topic. A reached goal, a passed date or being behind always comes first.
    Otherwise, the most important fact that wasn't the topic in the last 3 days."""
    recent = db.get_setting("recent_focus", [])
    cutoff = (today - timedelta(days=3)).isoformat()
    used = {f for d, f in recent if d >= cutoff and d != today.isoformat()}
    facts = engine.tips(today)
    if facts and facts[0]["id"] in engine.GOAL_FIRST:
        pick = facts[0]
    else:
        pick = next(
            (f for f in facts if f["id"] not in used), facts[0] if facts else None
        )
    if pick:
        recent = [
            (d, f) for d, f in recent if d >= cutoff and d != today.isoformat()
        ] + [(today.isoformat(), pick["id"])]
        db.set_setting("recent_focus", recent)
    return pick


# ------------------------------------------------------------------ profile and settings
@app.get("/api/profile")
def profile():
    today = db.today()
    counts = {
        t: db.one(f"SELECT COUNT(*) n FROM {t}")["n"]
        for t in ("spending", "income", "fund", "imports")
    }
    return {
        "name": db.get_setting("name"),
        "default_payment": db.get_setting("default_payment", "account"),
        "goal": engine.goal_status(today),
        "counts": counts,
        "ai": ai.status(),
        "imports": db.q("SELECT * FROM imports ORDER BY created DESC"),
        "goals": db.q(
            "SELECT g.*, (SELECT COALESCE(SUM(amount),0) FROM fund WHERE goal_id=g.id) saved "
            "FROM goals g WHERE status!='active' ORDER BY created DESC"
        ),
        "devtools": devtools_on(),
    }


@app.patch("/api/settings")
def settings(s: SettingsIn):
    if s.name is not None:
        db.set_setting("name", s.name.strip() or None)
    if s.default_payment:
        db.set_setting("default_payment", s.default_payment)
    devlog.event("settings", sent=s.model_dump(exclude_none=True))
    return {"ok": True}


@app.post("/api/parse-money")
def parse_money_api(t: TextIn):
    out = parse_money(t.text)
    devlog.event("read_amount", you_typed=t.text, code_read=out)
    return out


@app.post("/api/sample")
def load_sample():
    sample.load()
    devlog.event("load_sample")
    return {"ok": True}


# ------------------------------------------------------------------ testing tools
def devtools_on() -> bool:
    """The testing card and its endpoints stay off unless BUDGETWISE_DEVTOOLS is turned on."""
    return os.getenv("BUDGETWISE_DEVTOOLS", "").strip().lower() in (
        "1",
        "true",
        "yes",
        "on",
    )


def _need_devtools() -> None:
    if not devtools_on():
        raise HTTPException(
            404, "Testing tools are off. Set BUDGETWISE_DEVTOOLS=1 to turn them on."
        )


@app.post("/api/reset")
def reset(r: ResetIn | None = None):
    """Empty the app. A copy of the run is saved under testing/ first, so nothing is lost.

    If saving the copy fails, the app is still emptied: the person asked for their data gone.
    """
    try:
        folder = archive.snapshot(r.note if r else None, clear=True)[
            "folder"
        ]  # None if there was nothing to save
    except Exception:
        db.reset()
        folder = None
    devlog.event("start_fresh", saved_previous_run_to=folder, by="Delete all my data")
    return {"ok": True, "saved_to": folder}


@app.get("/api/testing")
def testing():
    """Every saved test session, oldest first."""
    _need_devtools()
    return {
        "folder": str(archive.DIR),
        "dev_log_on": devlog.enabled(),
        "dev_log_file": str(devlog.path()),
        "sessions": archive.sessions(),
    }


@app.post("/api/testing/snapshot")
def testing_snapshot(s: SnapshotIn | None = None):
    """Save this run under testing/, then empty the app unless clear is off."""
    _need_devtools()
    s = s or SnapshotIn()
    session = archive.snapshot(s.note, clear=s.clear)
    devlog.event(
        "start_fresh" if s.clear else "save_copy",
        saved_previous_run_to=session["folder"],
        note=s.note,
        by="Testing tools card",
    )
    return {"ok": True, "session": session}


# ------------------------------------------------------------------ the web app
if (DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")


@app.get("/{path:path}", include_in_schema=False)
def spa(path: str):
    if path == "api" or path.startswith("api/"):
        raise HTTPException(404, "There is no such API endpoint.")
    target = DIST / path
    if path and target.is_file() and DIST in target.resolve().parents:
        return FileResponse(target)
    index = DIST / "index.html"
    if not index.is_file():
        raise HTTPException(
            404, "The web app isn't built. Run: cd web && npm install && npm run build"
        )
    return FileResponse(index)
