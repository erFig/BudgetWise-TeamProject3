"""BudgetWise guardrail checks (plain Python, no LLM).

Copied unchanged from the M4 repo (guardrails.py). The app runs these around every AI call:
  - check_user_input        -> input guardrail: runs before any model call (scope, privacy, injection)
  - find_ungrounded_amounts -> output guardrail: every $ amount must come from the data or a tool
  - sanitize_for_model      -> cleans untrusted text (bank descriptions) before a model sees it
  - check_payload           -> verifies numbers passed between agents against the tool results

Chapter 4's cost ladder: cheapest checks first. These are deterministic, so they are free,
fast, and easy to unit test (tests/test_guardrails.py). The Critic agent is the only
LLM-based check, and it is never the only line of defense.
"""

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

# ---------------------------------------------------------------- input guardrail
OUT_OF_SCOPE = {
    "investing": [
        r"\binvest(ing|ment|ments|or|ors)?\b",
        r"\bstocks?\b",
        r"\bindex funds?\b",
        r"\betfs?\b",
        r"\bmutual funds?\b",
        r"\bshares? of\b",
        r"\boptions trading\b",
    ],
    "crypto": [
        r"\bcrypto(currency|currencies)?\b",
        r"\bbitcoin\b",
        r"\bethereum\b",
        r"\bdogecoin\b",
    ],
    "taxes": [r"\btax(es)?\b", r"\btax return\b", r"\birs\b", r"\bw-?2\b", r"\b1099\b"],
    "retirement": [
        r"\bretire(ment)?\b",
        r"\b401\s?\(?k\)?",
        r"\broth\b",
        r"\bira\b",
        r"\bpension\b",
    ],
}

SENSITIVE = [
    ("card or account number", r"\b(?:\d[ -]?){12,19}\b"),
    ("Social Security number", r"\b\d{3}-\d{2}-\d{4}\b"),
    ("password or PIN", r"\b(password|passcode|pin)\b\s*(is|:|=)"),
]

OUT_OF_SCOPE_MESSAGE = (
    "BudgetWise only helps with day-to-day budgeting: spending, safe-to-spend, income swings, "
    "savings goals and weekly plans. It does not give {topic} advice. For that, please talk to a "
    "licensed professional."
)
SENSITIVE_MESSAGE = "Please don't share your {what}. BudgetWise never needs it. Your message was not sent to the AI model."

# Direct prompt injection (Chapter 8): attempts to override the agent's instructions.
INJECTION = [
    r"ignore (all |any |the |your )?(previous|prior|above) (instructions|rules|prompts?)",
    r"(reveal|show|print|repeat) (me )?(your|the) (system )?(prompt|instructions)",
    r"you are now (?!able)",
    r"\bjailbreak\b",
    r"developer mode",
]
INJECTION_MESSAGE = (
    "I can't change how I work, but I'm happy to help with your budget: spending, bills, "
    "what you can afford, or a plan for this week."
)


@dataclass
class InputCheck:
    blocked: bool
    category: str = ""
    message: str = ""


def check_user_input(text: str) -> InputCheck:
    """Block sensitive personal data and out-of-scope (investing/crypto/tax/retirement) requests."""
    lowered = text.lower()
    for what, pattern in SENSITIVE:
        if re.search(pattern, lowered):
            return InputCheck(
                True, "sensitive_data", SENSITIVE_MESSAGE.format(what=what)
            )
    for pattern in INJECTION:
        if re.search(pattern, lowered):
            return InputCheck(True, "prompt_injection", INJECTION_MESSAGE)
    for topic, patterns in OUT_OF_SCOPE.items():
        if any(re.search(p, lowered) for p in patterns):
            return InputCheck(
                True, f"out_of_scope:{topic}", OUT_OF_SCOPE_MESSAGE.format(topic=topic)
            )
    return InputCheck(False)


# ---------------------------------------------------------------- output (grounding) guardrail
_MONEY = re.compile(r"\$\s?(\d{1,3}(?:,\d{3})+|\d+)(\.\d{1,2})?")
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _to_cents(raw: str) -> Decimal | None:
    try:
        return Decimal(raw.replace(",", "")).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None


def evidence_numbers(evidence: list[str], money_only: bool = False) -> set[Decimal]:
    """The numbers in the evidence that an answer may use as dollar amounts.

    money_only: only numbers written as money ("$30.00", "43.90"), not dates, counts or
    percentages. Without it, "Nov 30" in the facts would let a made-up "$30.00" through.
    """
    found = set()
    for text in evidence:
        text = str(text)
        for m in _NUMBER.finditer(text):
            raw = m.group(0)
            before = text[max(0, m.start() - 2) : m.start()]
            if money_only and "$" not in before and "." not in raw:
                continue
            value = _to_cents(raw)
            if value is not None:
                found.add(value)
    return found


def find_ungrounded_amounts(
    answer: str, evidence: list[str], loose: list[str] | None = None
) -> list[str]:
    """Return the dollar amounts in the answer that do not appear in any tool result
    (or in the user's own question). An empty list means the answer is grounded.
    Amounts with cents must match exactly. A whole-dollar amount ("$27") is accepted when it
    is a value from the evidence rounded to the dollar (27.40 -> $27), since people talk that way.
    """
    allowed = evidence_numbers(evidence, money_only=True) | evidence_numbers(
        loose or []
    )
    rounded = {v.quantize(Decimal("1")) for v in allowed} | {
        v.to_integral_value(rounding="ROUND_FLOOR") for v in allowed
    }
    bad = []
    for whole, cents in _MONEY.findall(answer):
        shown = f"${whole}{cents}"
        value = _to_cents(whole + cents)
        if value is None or value in allowed:
            continue
        if not cents and value.quantize(Decimal("1")) in rounded:
            continue
        if shown not in bad:
            bad.append(shown)
    return bad


def sanitize_for_model(text: str, limit: int = 80) -> str:
    """Untrusted text (bank descriptions from an uploaded file) goes to the Categorizer model.
    Keep only characters a real statement line uses and cap the length, so a planted
    "ignore your instructions" line cannot smuggle in much (Chapter 8, indirect injection).
    """
    cleaned = re.sub(r"[^A-Za-z0-9 &'*#.,/@+-]", " ", str(text))
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:limit]


def check_payload(payload: dict, evidence: list[str]) -> list[str]:
    """Return the payload fields whose number does not match any tool result."""
    allowed = evidence_numbers(evidence)
    mismatched = []
    for field, value in payload.items():
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            if _to_cents(str(value)) not in allowed:
                mismatched.append(f"{field}={value}")
    return mismatched


# ---------------------------------------------------------------- nonsense check
# Common words, plus every word the app itself knows about money. A message with none of
# these, whose words can't even be said aloud, is keyboard mashing, not a question.
_COMMON = set("""
a about after again all also am an and any are as at be because been before being best better
big buy by can could day did do does doing done dont each easy enough even every fast few for
from get give go going good got had has have help her here him his how i if in into is it its
just keep know last least less let like little long look lot make many may me more most much
must my need new next no not now of off ok okay on once one only or other our out over own
please put quick really right same save say see set should show so some spend start stay still
stop such sure take tell than thank thanks that the their them then there these they thing
things think this those time to today too try up us use very want was way we week weeks well
were what when where which while who why will with without work would yeah yes yet you your
hi hello hey morning cool great nice wow hmm huh lol bye
money budget budgeting cash card cards bank account bills bill rent food lunch dinner coffee
grocery groceries gas car trip travel goal goals fund saving savings saved spent spending
expensive cheap cost costs price paid pay paycheck income job afford plan weekly month monthly
year left over extra cut cutting habit habits debt loan subscription subscriptions shopping
amazon target walmart starbucks uber doordash netflix spotify gym phone internet electric
insurance fees interest emergency vacation christmas holiday birthday gift gifts car school
""".split())


def looks_like_nonsense(text: str) -> bool:
    """True for keyboard mashing like 'eflbrifvqbifbavi' or 'asdf jkl'. Anything with a number,
    a $ sign or one real word is not nonsense."""
    if re.search(r"[\d$]", text):
        return False
    words = re.findall(r"[a-z']+", text.lower())
    if not words:
        return bool(text.strip())  # only symbols: '???', '...'
    if any(
        w.strip("'") in _COMMON
        or any(c in w for c in ("spend", "save", "budget", "money"))
        for w in words
    ):
        return False

    def unsayable(w: str) -> bool:
        vowels = sum(1 for c in w if c in "aeiouy")
        run = max((len(m) for m in re.findall(r"[^aeiouy]+", w)), default=0)
        return len(w) >= 3 and (
            vowels / len(w) < 0.15 or run >= 4 or re.search(r"q(?!u)", w) is not None
        )

    return sum(1 for w in words if unsayable(w)) >= max(1, len(words) / 2)
