"""Turn a typed sentence into a PRE-FILLED form. Plain code, no AI, nothing is saved.

(From the first prototype, plus read_message(), which decides what kind of sentence it is.)

This is the fix for the biggest pattern in M4 testing: the AI rejected or misread normal
sentences ("December 25th", "about 1900", "$20 on lunch and $4 on snacks"). Here the
sentence only fills in the same buttons and fields the user could tap. The user always
sees the result and confirms it, and anything the parser is unsure about is left blank
for the user to pick, never guessed.
"""

from __future__ import annotations

import calendar
import re
from datetime import date, timedelta

from .categories import KEYWORDS, label

MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m}
MONTHS.update({m.lower(): i for i, m in enumerate(calendar.month_abbr) if m})
MONTHS["sept"] = 9
WEEKDAYS = {d.lower(): i for i, d in enumerate(calendar.day_name)}
WEEKDAYS.update({d.lower(): i for i, d in enumerate(calendar.day_abbr)})
NUMBER_WORDS = {
    "a": 1,
    "an": 1,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "couple": 2,
    "a couple": 2,
    "a couple of": 2,
    "few": 3,
    "a few": 3,
}
APPROX = re.compile(
    r"\b(about|around|roughly|approximately|approx|almost|nearly|like|or so|ish)\b|~"
)

_MONTH_RE = "|".join(sorted(MONTHS, key=len, reverse=True))
_WD_RE = "|".join(sorted(WEEKDAYS, key=len, reverse=True))
_NUMWORD_RE = "|".join(
    sorted((k for k in NUMBER_WORDS if " " not in k), key=len, reverse=True)
)

# A money amount: "$1,900", "1900", "2.5k", "$24.50". Lookarounds keep dates and "2 years" out.
_AMOUNT = re.compile(
    r"(?<![\w/.-])(\$\s?)?(\d{1,3}(?:,\d{3})+(?![\d,])|\d+(?![\d,]))(\.\d{1,2})?(?!\d)\s?(k\b)?"
    r"(?!\s*(?:/|-\d|st\b|nd\b|rd\b|th\b|days?\b|weeks?\b|months?\b|years?\b|yrs?\b|hours?\b|hrs?\b|am\b|pm\b|%|percent))"
)


def _num_from_word(w: str) -> int | None:
    w = w.strip().lower()
    if w.isdigit():
        return int(w)
    return NUMBER_WORDS.get(w)


def find_amounts(text: str) -> list[dict]:
    """Every money-looking number in the text, with its position. Dates are excluded."""
    out = []
    low = text.lower()
    for m in _AMOUNT.finditer(low):
        dollar, whole, cents, k = m.group(1), m.group(2), m.group(3) or "", m.group(4)
        before = low[max(0, m.start() - 12) : m.start()]
        # "december 25", "dec 25 2026", "august 2027": that number is part of a date.
        if not dollar and re.search(
            rf"\b({_MONTH_RE})\.?\s*(\d{{1,2}}(st|nd|rd|th)?,?\s*)?$", before
        ):
            continue
        value = float(whole.replace(",", "") + cents)
        if k:
            value *= 1000
        if value <= 0:
            continue
        out.append(
            {
                "value": round(value, 2),
                "start": m.start(),
                "end": m.end(),
                "dollar": bool(dollar),
            }
        )
    return out


def parse_money(text: str) -> dict:
    """For a single number field (balance, paycheck): "about 1900", "$2,678", "2.6k"."""
    amounts = find_amounts(text or "")
    if not amounts:
        return {"amount": None, "approx": False}
    pick = next((a for a in amounts if a["dollar"]), amounts[0])
    return {
        "amount": pick["value"],
        "approx": bool(APPROX.search((text or "").lower())),
    }


# ------------------------------------------------------------------ dates
def _holiday(word: str, today: date) -> date | None:
    def upcoming(month: int, day: int) -> date:
        d = date(today.year, month, day)
        return d if d >= today else date(today.year + 1, month, day)

    if "christmas" in word or "xmas" in word:
        return upcoming(12, 25)
    if "new year" in word:
        return upcoming(1, 1)
    if "valentine" in word:
        return upcoming(2, 14)
    if "halloween" in word:
        return upcoming(10, 31)
    if "fourth of july" in word or "4th of july" in word or "july 4th" in word:
        return upcoming(7, 4)
    if "thanksgiving" in word:
        for year in (today.year, today.year + 1):
            thursdays = [d for d in range(1, 31) if date(year, 11, d).weekday() == 3]
            d = date(year, 11, thursdays[3])
            if d >= today:
                return d
    return None


def _add(today: date, n: int, unit: str) -> date:
    unit = unit.rstrip("s")
    if unit == "day":
        return today + timedelta(days=n)
    if unit == "week":
        return today + timedelta(weeks=n)
    if unit in ("month", "year", "yr"):
        months = n * (12 if unit in ("year", "yr") else 1)
        m = today.month - 1 + months
        y, m = today.year + m // 12, m % 12 + 1
        return date(y, m, min(today.day, calendar.monthrange(y, m)[1]))
    return today


def parse_date(text: str, today: date, direction: str = "future") -> dict:
    """Find a date in plain words. direction='past' for purchases, 'future' for goals and paydays.

    Returns {"date": iso or None, "matched": the words used}. Unknown -> None (the user picks).
    """
    low = (text or "").lower()

    if re.search(r"\btoday\b|\btonight\b|\bthis morning\b", low):
        return {"date": today.isoformat(), "matched": "today"}
    if re.search(r"\byesterday\b|\blast night\b", low):
        return {"date": (today - timedelta(days=1)).isoformat(), "matched": "yesterday"}
    if re.search(r"\btomorrow\b", low):
        return {"date": (today + timedelta(days=1)).isoformat(), "matched": "tomorrow"}

    m = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", low)
    if m:
        return {
            "date": date(int(m[1]), int(m[2]), int(m[3])).isoformat(),
            "matched": m[0],
        }

    m = re.search(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b", low)
    if m:
        month, day = int(m[1]), int(m[2])
        year = int(m[3]) + (2000 if m[3] and len(m[3]) == 2 else 0) if m[3] else None
        d = _month_day(month, day, year, today, direction)
        if d:
            return {"date": d.isoformat(), "matched": m[0]}

    # "december 25th", "dec 25, 2026"
    m = re.search(
        rf"\b({_MONTH_RE})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(\d{{4}}))?\b", low
    )
    if m:
        d = _month_day(
            MONTHS[m[1]], int(m[2]), int(m[3]) if m[3] else None, today, direction
        )
        if d:
            return {"date": d.isoformat(), "matched": m[0]}
    # "25th of december", "25 december"
    m = re.search(
        rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?({_MONTH_RE})\b(?:,?\s+(\d{{4}}))?",
        low,
    )
    if m:
        d = _month_day(
            MONTHS[m[2]], int(m[1]), int(m[3]) if m[3] else None, today, direction
        )
        if d:
            return {"date": d.isoformat(), "matched": m[0]}

    # Holidays come after exact dates ("for christmas by december 20" means Dec 20) but before
    # rough ones ("for christmas which is in about a month" means Dec 25, not "in a month").
    for word in (
        "christmas",
        "xmas",
        "new year",
        "valentine",
        "halloween",
        "fourth of july",
        "4th of july",
        "july 4th",
        "thanksgiving",
    ):
        if word in low:
            d = _holiday(word, today)
            if d:
                return {"date": d.isoformat(), "matched": word}

    # "2 days ago", "two days ago", "a week ago"
    m = re.search(rf"\b(\d+|{_NUMWORD_RE})\s+(day|days|week|weeks)\s+ago\b", low)
    if m:
        n = _num_from_word(m[1]) or 1
        days = n * (7 if m[2].startswith("week") else 1)
        return {"date": (today - timedelta(days=days)).isoformat(), "matched": m[0]}

    # "in about a month", "in 2 years", "within six weeks"
    m = re.search(
        rf"\b(?:in|within)\s+(?:about\s+|around\s+|roughly\s+|like\s+)?(\d+|{_NUMWORD_RE})\s+(days?|weeks?|months?|years?|yrs?)\b",
        low,
    )
    if m:
        n = _num_from_word(m[1]) or 1
        return {"date": _add(today, n, m[2]).isoformat(), "matched": m[0]}

    if re.search(r"\bnext week\b", low):
        return {"date": (today + timedelta(days=7)).isoformat(), "matched": "next week"}
    if re.search(r"\bnext month\b", low):
        return {"date": _add(today, 1, "month").isoformat(), "matched": "next month"}
    if re.search(r"\bend of (the |this )?month\b", low):
        last = calendar.monthrange(today.year, today.month)[1]
        return {
            "date": date(today.year, today.month, last).isoformat(),
            "matched": "end of the month",
        }
    if re.search(r"\bend of (the |this )?year\b", low):
        return {
            "date": date(today.year, 12, 31).isoformat(),
            "matched": "end of the year",
        }
    if re.search(r"\bnext year\b", low):
        return {"date": _add(today, 1, "year").isoformat(), "matched": "next year"}

    # Weekday: "friday", "next friday", "last friday". Short forms that are also normal words
    # ("sat", "sun", "mon", "wed") are skipped so "I sat down" is not read as a date.
    m = re.search(rf"\b(next|this|last|on)?\s*({_WD_RE})\b", low)
    if m and m[2] not in ("sat", "sun", "mon", "wed"):
        target = WEEKDAYS[m[2]]
        if m[1] == "last" or (direction == "past" and m[1] != "next"):
            d = today - timedelta(days=(today.weekday() - target) % 7 or 7)
        else:
            delta = (target - today.weekday()) % 7 or 7
            if m[1] == "next" and delta <= 3:
                delta += 7  # said on Thursday, "next Friday" usually means a week from tomorrow
            d = today + timedelta(days=delta)
        return {"date": d.isoformat(), "matched": m[0].strip()}

    # Month alone: "by december", "august 2027" -> last day of that month
    m = re.search(rf"\b({_MONTH_RE})\b\.?(?:\s+(\d{{4}}))?", low)
    if m and (m[1] != "may" or re.search(r"\b(by|in|until|before)\s+may\b", low)):
        month = MONTHS[m[1]]
        year = int(m[2]) if m[2] else today.year
        if not m[2] and (
            month < today.month if direction == "future" else month > today.month
        ):
            year += 1 if direction == "future" else -1
        last = calendar.monthrange(year, month)[1]
        return {"date": date(year, month, last).isoformat(), "matched": m[0].strip()}

    return {"date": None, "matched": ""}


def _month_day(
    month: int, day: int, year: int | None, today: date, direction: str
) -> date | None:
    try:
        if year:
            return date(year, month, day)
        d = date(today.year, month, day)
    except ValueError:
        return None
    if direction == "future" and d < today:
        d = date(today.year + 1, month, day)
    if direction == "past" and d > today:
        d = date(today.year - 1, month, day)
    return d


# ------------------------------------------------------------------ categories and payment
def find_category(text: str) -> tuple[str | None, str]:
    low = text.lower()
    best = (None, "")
    for cat, words in KEYWORDS.items():
        for w in words:
            if re.search(rf"\b{re.escape(w)}\b", low) and len(w) > len(best[1]):
                best = (cat, w)
    return best


def find_payment(text: str) -> str | None:
    low = text.lower()
    if (
        re.search(r"credit|on (my|the) card\b|\bcard\b(?! number)", low)
        and "debit" not in low
    ):
        return "card"
    if re.search(
        r"\bdebit\b|\bcash\b|\bchecking\b|\bbank account\b|\bvenmo\b|\bzelle\b", low
    ):
        return "account"
    return None


# ------------------------------------------------------------------ spending sentences
_SPLIT_WORDS = re.compile(r"\b(and|plus|then|also)\b|[,;+&]")


def parse_spending(text: str, today: date, default_payment: str = "account") -> dict:
    """ "$20 on lunch and $4 on snacks" -> two pre-filled rows the user confirms."""
    text = (text or "").strip()
    amounts = find_amounts(text)
    when = parse_date(text, today, direction="past")
    payment = find_payment(text)
    items = []
    for i, a in enumerate(amounts):
        after_end = amounts[i + 1]["start"] if i + 1 < len(amounts) else len(text)
        after = text[a["end"] : after_end]
        # Between two amounts, the LAST "and" / "," is where the next item starts:
        # in "100 dinner also hotel, 40 bus", the "also" is inside this item.
        cuts = list(_SPLIT_WORDS.finditer(after))
        after_own = (
            after[: cuts[-1].start()]
            if cuts and i + 1 < len(amounts)
            else re.split(r"[,;?!]|\s-\s", after)[0]
        )
        before_start = amounts[i - 1]["end"] if i else 0
        before = text[before_start : a["start"]]
        if i:
            # Only the words after the last "and" / "," belong to this item: in "60 dinner and
            # 40 widget", "dinner" is the first item's, so the widget is not dinner.
            splits = list(_SPLIT_WORDS.finditer(before))
            before = before[splits[-1].end() :] if splits else ""
        cat, word = find_category(after_own)
        if not cat:
            cat, word = find_category(before)
        if not cat and len(amounts) == 1:
            cat, word = find_category(text)
        frag = _note_from(
            after_own
            if (word and word in after_own.lower()) or not word
            else before + " " + after_own
        )
        note = (
            frag
            if (frag and (not word or word in frag.lower()))
            else (word.title() if word else frag)
        )
        items.append(
            {
                "amount": a["value"],
                "category": cat,
                "category_label": label(cat) if cat else None,
                "note": note,
                "date": when["date"] or today.isoformat(),
                "payment": payment or default_payment,
                "payment_was_said": payment is not None,
                "needs": [] if cat else ["category"],
            }
        )
    return {
        "items": items,
        "date_words": when["matched"],
        "message": (
            None
            if items
            else 'I couldn\'t find an amount. Type it like "$24 on food" or use the buttons.'
        ),
    }


def _note_from(fragment: str) -> str:
    """A short note from the words around an amount: "dinner also hotel" -> "Dinner, Hotel"."""
    fragment = _SPLIT_WORDS.sub(
        ",", fragment.lower()
    )  # 'and', 'also', '&' between two things
    words = re.sub(
        r"\b(on|at|for|from|to|the|a|an|my|some|i|spent|paid|bought|got|today|yesterday|"
        r"with|using|credit|debit|card|cash|ago|days?|last|night|this|morning|dollars?|bucks|"
        r"one|two|three|four|five|six|seven|couple|few|of|and|it|was|for)\b",
        " ",
        fragment.lower(),
    )
    words = re.sub(r"[^a-z0-9', -]", " ", words)
    words = re.sub(r"\s*,[\s,]*", ", ", words)  # one comma between parts
    words = re.sub(r"\s+", " ", words).strip(" ,")
    return words[:40].strip(" ,").title() if words else ""


# ------------------------------------------------------------------ goal sentences
GOAL_NOUNS = [
    "emergency fund",
    "vacation",
    "trip",
    "car",
    "christmas",
    "holidays",
    "laptop",
    "computer",
    "phone",
    "classes",
    "college",
    "tuition",
    "school",
    "wedding",
    "house",
    "apartment",
    "rent deposit",
    "deposit",
    "concert",
    "birthday",
    "moving",
    "debt",
    "credit card",
    "ps5",
    "playstation",
    "bike",
    "camera",
    "travel",
    "savings",
]


def parse_goal(text: str, today: date) -> dict:
    """ "I would like to save $1000 for christmas which is in about a month" -> name, amount, date."""
    text = (text or "").strip()
    low = text.lower()
    amounts = find_amounts(text)
    target = None
    if amounts:
        target = next(
            (a["value"] for a in amounts if a["dollar"]),
            max(a["value"] for a in amounts),
        )
    when = parse_date(text, today, direction="future")
    name = None
    m = re.search(
        r"\b(?:for|towards?|toward)\s+(?:a|an|my|the|our)?\s*([a-z][a-z' -]{1,40}?)(?=\s+(?:which|that|by|in|before|until|within|next|this|so)\b|[,.!?]|$)",
        low,
    )
    if m:
        name = m[1].strip()
    if not name:
        name = next(
            (n for n in GOAL_NOUNS if re.search(rf"\b{re.escape(n)}\b", low)), None
        )
    if (
        name
        and (when["matched"] and name in when["matched"])
        and name not in ("christmas",)
    ):
        name = None
    needs = [
        k
        for k, v in (("amount", target), ("deadline", when["date"]), ("name", name))
        if not v
    ]
    return {
        "name": name.title() if name else None,
        "target": target,
        "deadline": when["date"],
        "deadline_words": when["matched"],
        "needs": needs,
    }


# ------------------------------------------------------------------ what kind of message is this?
_Q_START = re.compile(
    r"^\s*(how|what|why|where|when|which|who|should|can|could|would|is|are|am|do|does|did|will|any|tips?|help|give me|tell me|explain|show me)\b"
)
_AFFORD = re.compile(
    r"\bcan i afford\b|\bafford\b|\bshould i (buy|get|spend)\b|\bis it (ok|okay|fine) (if i|to) (buy|spend|get)\b|\bworth (it|buying)\b"
)
_FUND_TAKE = re.compile(
    r"\b(took|take|taking|withdr\w*|pull(ed)?|used|borrow(ed)?|move[d]?)\b.{0,30}\b(from|out of)\b.{0,12}\b(fund|savings|goal|jar)\b"
)
_FUND_ADD = re.compile(
    r"\b(add(ed)?|put|putting|move[d]?|deposit(ed)?|transfer(red)?|stash(ed)?)\b.{0,30}\b(fund|goal|savings|jar|aside|away)\b"
    r"|\b(saved|set aside|put away|put aside)\b(?!.{0,20}\bon\b)"
)
_INCOME = re.compile(
    r"\bgot paid\b|\bpaid me\b|\bearned\b|\bi made\b|\bmade \$|\breceived\b|\btips?\b|\bpayout\b|\bpaycheck\b|\bpayday\b"
    r"|\bincome\b|\bgot \$?\d[\d,.]*\s*(k\b|dollars|bucks)?\s*(from|for (a |my |the )?(gig|job|shift|work|deliver\w*|lawn\w*|babysit\w*|tutor\w*|side))"
    r"|\b(gig|shift|side job|doordash|ubered|lyft) (paid|money)\b|\bcashed\b"
)
_GOAL = re.compile(
    r"\b(save|saving) (up )?(for|toward)\b|\bnew goal\b|\bgoal (is|of|to)\b|\bwant to save\b|\bsaving goal\b"
)
_SPEND = re.compile(
    r"\b(spent|spend|paid|pay|bought|buy|got|grabbed|ordered|purchased|cost|charged|bill|tipped)\b"
)


def read_message(text: str, today: date, default_payment: str = "account") -> dict:
    """Decide what a typed message is, in plain code. Returns an intent and a pre-filled draft.

    intents: spend, income, fund_add, fund_take, goal, afford, unclear (an amount but no idea what
    it is), question (goes to the AI coach). Nothing is saved: every draft is shown to the user
    to confirm or fix.
    """
    raw = (text or "").strip()
    low = raw.lower()
    amounts = find_amounts(raw)
    first = amounts[0]["value"] if amounts else None
    is_question = raw.endswith("?") or bool(_Q_START.search(low))

    if amounts and _AFFORD.search(low):
        return {"intent": "afford", "amount": first}
    if amounts and _FUND_TAKE.search(low):
        when = parse_date(raw, today, "past")
        return {
            "intent": "fund_take",
            "amount": first,
            "date": when["date"] or today.isoformat(),
        }
    if amounts and _FUND_ADD.search(low) and not is_question:
        when = parse_date(raw, today, "past")
        return {
            "intent": "fund_add",
            "amount": first,
            "date": when["date"] or today.isoformat(),
        }
    if amounts and _INCOME.search(low) and not is_question:
        when = parse_date(raw, today, "past")
        note = _income_note(raw)
        return {
            "intent": "income",
            "amount": first,
            "date": when["date"] or today.isoformat(),
            "note": note,
        }
    if amounts and _GOAL.search(low):
        g = parse_goal(raw, today)
        return {"intent": "goal", **g}
    if is_question and not (
        amounts and _SPEND.search(low) and re.search(r"\b(spent|paid|bought)\b", low)
    ):
        return {"intent": "question"}
    if amounts:
        sp = parse_spending(raw, today, default_payment)
        if _SPEND.search(low) or any(i["category"] for i in sp["items"]):
            return {"intent": "spend", **sp}
        note = _note_from(raw)
        return {
            "intent": "unclear",
            "amount": first,
            "date": parse_date(raw, today, "past")["date"] or today.isoformat(),
            "note": "" if re.fullmatch(r"[\d .$]*", note) else note,
        }
    return {"intent": "question"}


def _income_note(text: str) -> str:
    low = text.lower()
    m = re.search(
        r"\b(?:from|for)\s+(?:a |an |my |the )?([a-z][a-z' -]{1,30}?)(?=\s+(?:today|yesterday|last|this|on)\b|[,.!]|$)",
        low,
    )
    if m:
        return m[1].strip().title()
    for w in (
        "doordash",
        "uber",
        "lyft",
        "instacart",
        "tips",
        "paycheck",
        "gig",
        "shift",
        "tutoring",
        "babysitting",
    ):
        if w in low:
            return w.title()
    return "Money in"
