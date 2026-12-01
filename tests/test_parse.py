"""Typed sentences become pre-filled forms (plain code). Includes the exact inputs that failed in M4 testing."""

from datetime import date

import pytest

from bw.parse import parse_goal, parse_money, read_message

T = date(2026, 11, 26)


@pytest.mark.parametrize(
    "text,intent",
    [
        ("spent $20 on lunch and $4 on snacks", "spend"),
        ("$12 chipotle", "spend"),
        ("paid rent 690", "spend"),
        ("put $15 in my fund", "fund_add"),
        ("saved $10 today", "fund_add"),
        ("I took $30 out of my savings", "fund_take"),
        ("got paid $80 for a gig", "income"),
        ("made $64 in tips last night", "income"),
        ("received 250 from doordash yesterday", "income"),
        ("can I afford a $60 dinner?", "afford"),
        ("How much did I spend on food?", "question"),
        ("Is $50 a week too much for groceries?", "question"),
        ("I want to save $1000 for christmas", "goal"),
        ("45", "unclear"),
    ],
)
def test_intents(text, intent):
    assert read_message(text, T)["intent"] == intent


def test_two_purchases_in_one_sentence():
    items = read_message("spent $20 on lunch and $4 on snacks", T)["items"]
    assert [(i["amount"], i["category"]) for i in items] == [
        (20.0, "dining"),
        (4.0, "dining"),
    ]


def test_trailing_question_not_in_note():
    item = read_message("I spent $25 at target, was that bad?", T)["items"][0]
    assert item["note"] == "Target" and item["category"] == "shopping"


def test_m4_failed_inputs():
    assert parse_money("about 1900")["amount"] == 1900.0  # T02
    g = parse_goal(
        "I would like to save $1000 for christmas which is in about a month", T
    )  # T05
    assert g["target"] == 1000.0 and g["deadline"] == "2026-12-25"
    assert parse_goal("save $500 by 12/25/2026", T)["deadline"] == "2026-12-25"


def test_dates_relative():
    assert read_message("got $85 from doordash yesterday", T)["date"] == "2026-11-25"


def test_exact_date_beats_holiday_word():
    assert (
        parse_goal("I want to save $800 for christmas by december 20", T)["deadline"]
        == "2026-12-20"
    )


def test_dinner_also_hotel():
    """Typed in testing on 30 Nov: the 'also' was left in the note."""
    items = read_message("90 dinner, 100 dinner also hotel, 40 bus ticket", T)["items"]
    assert [(i["amount"], i["category"], i["note"]) for i in items] == [
        (90.0, "dining", "Dinner"),
        (100.0, "dining", "Dinner, Hotel"),
        (40.0, "transport", "Bus Ticket"),
    ]


def test_an_item_never_borrows_the_word_before_it():
    items = read_message("60 dinner and 40 widget", T)["items"]
    assert items[1]["category"] is None and items[1]["note"] == "Widget"


def test_travel_words():
    for text in (
        "120 hotel",
        "$300 flight",
        "airbnb 210",
        "spent 85 on a plane ticket",
    ):
        assert read_message(text, T)["items"][0]["category"] == "travel", text
