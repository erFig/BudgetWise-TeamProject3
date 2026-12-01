"""Budgeting guides (knowledge/*.md, the same Penn State Extension and CFPB guides as M4).

Search is plain keyword scoring (the TF-IDF idea from Chapter 6), done in code before the
model is called. This was M4's fallback; for five short guides it is fast, needs no
ChromaDB install, and always returns something.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KNOWLEDGE_DIR = ROOT / "knowledge"
STOP = set(
    "a an the and or of to in on for with is are be it this that your you i my me can how what when do does "
    "should would could much many so if at by as from about than then up out more most less".split()
)


SYNONYMS = {
    "eating": ["coffee", "delivery", "leak"],
    "restaurant": ["dining", "food"],
    "takeout": ["dining", "food"],
    "food": ["eating", "coffee", "delivery", "groceries"],
    "eat": ["eating", "delivery"],
    "paycheck": ["income", "pay"],
    "pay": ["income", "paycheck"],
    "different": ["irregular", "varies", "changes"],
    "change": ["irregular", "varies"],
    "unpredictable": ["irregular"],
    "gig": ["irregular", "income"],
    "cut": ["cutting", "discretionary"],
    "spend": ["spending", "discretionary"],
    "emergency": ["buffer", "emergency"],
}


# Words that appear in almost every money question carry little meaning on their own.
WEAK = {
    "save": 0.3,
    "saving": 0.3,
    "money": 0.3,
    "track": 0.2,
    "week": 0.5,
    "spend": 0.5,
    "spending": 0.5,
}


def _stem(w: str) -> str:
    for suf in ("ings", "ing", "es", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 4:
            return w[: -len(suf)]
    return w


def _words(text: str, expand: bool = False) -> list[str]:
    out = []
    for w in re.findall(r"[a-z]+", text.lower()):
        if w in STOP or len(w) <= 2:
            continue
        out.append(_stem(w))
        if expand:
            out.extend(_stem(x) for x in SYNONYMS.get(_stem(w), SYNONYMS.get(w, [])))
    return out


@lru_cache(maxsize=1)
def chunks() -> list[dict]:
    out = []
    for path in sorted(KNOWLEDGE_DIR.glob("*.md")):
        title, section, body, sources, mine = path.stem, None, [], "", []
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("# "):
                title = line[2:].strip()
            elif line.startswith("## "):
                if section:
                    mine.append(
                        {"title": title, "section": section, "body": " ".join(body)}
                    )
                section, body = line[3:].strip(), []
            elif line.startswith("Sources:"):
                sources = line[len("Sources:") :].strip()
            elif line.strip():
                body.append(line.strip())
        if section:
            mine.append({"title": title, "section": section, "body": " ".join(body)})
        for c in mine:
            c["source"] = path.name
            c["sources"] = sources
            c["words"] = Counter(
                _words(c["title"] + " " + c["section"] + " " + c["body"])
            )
        out.extend(mine)
    return out


def search(query: str, k: int = 3) -> list[dict]:
    cs = chunks()
    n = len(cs)
    df = Counter(w for c in cs for w in set(c["words"]))
    q = _words(query, expand=True)
    scored = []
    for c in cs:
        score = sum(
            WEAK.get(w, 1.0)
            * (1 + math.log(c["words"][w]))
            * math.log((n + 1) / (df[w] + 0.5))
            for w in q
            if c["words"][w]
        )
        scored.append((score, c))
    scored.sort(key=lambda x: -x[0])
    top = [c for s, c in scored[:k] if s > 0] or [c for _, c in scored[:1]]
    return [
        {k2: c[k2] for k2 in ("title", "section", "body", "source", "sources")}
        for c in top
    ]
