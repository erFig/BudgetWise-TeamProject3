"""AI safety nets, with a fake model (no network)."""

import asyncio
import json

import pytest

from bw import ai


@pytest.fixture
def fake(monkeypatch):
    replies = []
    monkeypatch.setattr(ai, "available", lambda: True)

    async def run(name, instructions, prompt, temperature=0.3):
        return replies.pop(0)

    monkeypatch.setattr(ai, "_run", run)
    return replies


FACTS = {"goal": {"name": "Emergency fund", "remaining": 780.0}, "x": 25.14}
FOCUS = {
    "id": "top_dining",
    "title": "Dining is your biggest flexible spending",
    "detail": "$430.94 in 30 days.",
    "idea": {"days_sooner": 58},
}


def test_grounded_advice_is_used(fake):
    fake.append(
        json.dumps(
            {
                "title": "Small cut, big help",
                "message": "Cutting food by $25.14 helps your Emergency fund.",
            }
        )
    )
    out = asyncio.run(ai.daily_advice(FACTS, FOCUS))
    assert out["source"] == "ai" and "$25.14" in out["message"]


def test_made_up_amount_falls_back(fake):
    bad = json.dumps({"title": "Save", "message": "Save $99.99 a week."})
    fake.extend([bad, bad])
    out = asyncio.run(ai.daily_advice(FACTS, FOCUS))
    assert out["source"] == "calculated" and "$99.99" not in out["message"]


def test_trailing_question_removed(fake):
    fake.append(
        json.dumps(
            {"title": "Nice", "message": "Skip one takeout today. Want more tips?"}
        )
    )
    out = asyncio.run(ai.daily_advice(FACTS, FOCUS))
    assert out["message"] == "Skip one takeout today."


def test_chat_rejected_twice_gives_a_calculated_answer(fake):
    fake.extend(["You should save $123.45.", "Still $123.45."])
    out = asyncio.run(ai.answer("how do I save?", FACTS, []))
    assert out["source"] == "calculated" and out["ai_failed"]
    assert "$123.45" not in out["text"] and "couldn't answer just now" in out["text"]


def test_chat_guardrail_blocks_before_model(fake):
    out = asyncio.run(ai.answer("should I buy bitcoin?", FACTS, []))
    assert out["source"] == "guardrail" and not fake or out["source"] == "guardrail"


def test_review_fallback_without_ai():
    findings = [
        {
            "id": "total",
            "title": "$90.00 spent in November",
            "detail": "Across 3 purchases.",
        },
        {"id": "top_everyday", "title": "Dining was the biggest", "detail": "$90.00."},
    ]
    out = asyncio.run(ai.review(findings, FACTS))
    assert out["source"] == "calculated"
    assert out["summary"] == "$90.00 spent in November. Across 3 purchases."
    assert out["points"] == ["Dining was the biggest. $90.00."]


def test_amounts_always_show_cents(fake):
    from bw import engine, ledger

    gid = ledger.create_goal("Trip", 500, "2027-02-27")
    ledger.move_fund(gid, 5.5, "2026-11-26")
    facts = engine.facts_for_ai()
    assert (
        facts["goal"]["saved"] == "$5.50" and facts["goal"]["still_to_go"] == "$494.50"
    )
    fake.append("You have $5.5 saved, $494.5 to go, 1 % of the way.")
    out = asyncio.run(ai.answer("how am I doing?", facts, []))
    assert out["source"] == "ai"
    assert "$5.50" in out["text"] and "$494.50" in out["text"] and "1%" in out["text"]


# ------------------------------------------------------------------ the chat after testing on 30 Nov
def test_line_breaks_and_bullets_survive(fake):
    fake.append(
        "Here is what I'd do.\n- Move $50.00 to the fund on payday.\n- Trim dining a little."
    )
    out = asyncio.run(
        ai.answer(
            "how do I save more?", {**FACTS, "insights": ["$50.00 left over."]}, []
        )
    )
    assert out["source"] == "ai"
    assert out["text"].splitlines()[1] == "- Move $50.00 to the fund on payday."


def test_the_source_moves_from_the_text_to_the_line_under_it(fake):
    fake.append("Save a little each week.\nGUIDE: Reaching a savings goal")
    out = asyncio.run(ai.answer("how do I reach my goal?", FACTS, []))
    assert "GUIDE" not in out["text"] and "Source" not in out["text"]
    assert out["sources"] and out["sources"][0].startswith(
        "Reaching a savings goal (CFPB"
    )


def test_a_source_the_model_writes_anyway_is_moved_too(fake):
    fake.append("Save a little each week. Source: “Reaching a savings goal” – CFPB.")
    out = asyncio.run(ai.answer("how do I reach my goal?", FACTS, []))
    assert out["text"] == "Save a little each week." and out["sources"]


def test_the_calculated_answer_only_uses_real_numbers(fake):
    fake.extend(["Save $999.00.", "Save $999.00."])
    facts = {
        **FACTS,
        "insights": [
            "$1,281.55 left after spending in November so far. $4,907.18 came in."
        ],
    }
    out = asyncio.run(ai.answer("where is my money left over", facts, []))
    assert "$1,281.55" in out["text"] and "$999" not in out["text"]
    assert not ai._bad_amounts(out["text"], [facts])


def test_nonsense_never_reaches_the_model(client, fake):
    client.post(
        "/api/goal",
        json={"name": "Trip", "target": 500, "deadline": "2027-02-25", "saved": 0},
    )
    r = client.post("/api/chat", json={"text": "eflbrifvqbifbavi"}).json()
    assert r["source"] == "unclear" and "didn't catch that" in r["text"]
    assert [a["label"] for a in r["actions"]] == [
        "How am I doing on my goal?",
        "Where can I save money?",
    ]
    assert not fake or len(fake) == 0


def test_asking_to_change_the_plan_offers_the_goal_page(client):
    client.post(
        "/api/goal",
        json={"name": "Trip", "target": 500, "deadline": "2027-02-25", "saved": 0},
    )
    r = client.post(
        "/api/chat", json={"text": "i want to adjust how much i save"}
    ).json()
    assert {"label": "Change my goal", "to": "/you"} in r["actions"]


def test_the_ai_is_told_how_the_app_works(client, fake, monkeypatch):
    seen = {}

    async def run(name, instructions, prompt, temperature=0.3):
        seen["prompt"] = prompt
        return "Change the goal amount or date on the You tab."

    monkeypatch.setattr(ai, "_run", run)
    client.post(
        "/api/goal",
        json={"name": "Trip", "target": 500, "deadline": "2027-02-25", "saved": 0},
    )
    client.post("/api/chat", json={"text": "how do I change my weekly amount?"})
    assert "Edit goal" in seen["prompt"] and "how_the_app_works" in seen["prompt"]


def test_a_date_or_a_count_in_the_facts_is_not_a_dollar_amount():
    """Found live on 30 Nov: '$30.00-$40.00' passed because 'Nov 30' and '40%' were in the facts."""
    facts = {
        "today": "Mon, Nov 30",
        "share": "40%",
        "visits": "(4 times)",
        "plan": "$43.90",
        "left": 1281.55,
    }
    assert ai._bad_amounts(
        "Add an extra $30.00-$40.00.", [facts, "how do I save", []]
    ) == ["$30.00", "$40.00"]
    assert (
        ai._bad_amounts("Move $43.90, or about $1,282.", [facts, "how do I save", []])
        == []
    )
    assert (
        ai._bad_amounts(
            "A $60.00 dinner is fine.", [facts, "can I afford a 60 dinner", []]
        )
        == []
    )
