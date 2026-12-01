"""Developer log. Off unless BUDGETWISE_DEVLOG is turned on.

Writes one JSON line per turn to logs/dev_turns.jsonl, so a whole test session can be read
back afterwards: what you typed, how code read it, exactly what was sent to the model, what
the model said first, whether the checks rejected it and made it try again, and what you
finally saw on screen.

It also writes one line for everything else you do ("kind": "action"): setting up a goal,
typing in the What's new box and what code understood, saving, deleting, undoing, uploading
a file and how it was read, removing a file, changing the goal, and anything the app
refused, with the reason it gave.

It only records. It never changes what the app does, and a problem in here is swallowed so
it can never break a turn. The file holds your own numbers, so it is git-ignored.
"""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIMIT = 8000  # longest single piece of text kept, so one line stays readable
ON = ("1", "true", "yes", "on")


def enabled() -> bool:
    return os.getenv("BUDGETWISE_DEVLOG", "").strip().lower() in ON


def path() -> Path:
    return Path(
        os.getenv("BUDGETWISE_DEVLOG_FILE") or (ROOT / "logs" / "dev_turns.jsonl")
    )


def _short(value):
    """Keep long text readable and say how much was left out."""
    if isinstance(value, str) and len(value) > LIMIT:
        return value[:LIMIT] + f"... [{len(value) - LIMIT} more characters]"
    if isinstance(value, dict):
        return {k: _short(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_short(v) for v in value]
    return value


def event(action: str, **fields) -> None:
    """One line for something the person did that isn't an AI turn."""
    write("action", action=action, **fields)


def write(kind: str, **fields) -> None:
    """Add one line to the log. kind is 'chat', 'daily', 'review' or 'action'."""
    if not enabled():
        return
    try:
        file = path()
        file.parent.mkdir(parents=True, exist_ok=True)
        row = {
            "at": datetime.now().isoformat(timespec="seconds"),
            "kind": kind,
            **{k: _short(v) for k, v in fields.items() if v is not None},
        }
        with file.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, default=str, ensure_ascii=False) + "\n")
    except Exception:
        pass  # logging must never break a turn
