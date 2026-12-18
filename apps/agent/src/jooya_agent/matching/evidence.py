"""Reasons for and against an opening, each with the words of the posting it rests on.

``{"side": "for"|"against", "about": …, "name": …, "quote": …, "by": "rule"|"model"}``. ``quote`` is
always copied from the posting; it is empty only when the reason is that the posting says nothing."""

import re
from typing import Any, Dict, List, Optional

from jooya_agent.matching.explainer import mentions

PER_SIDE = 3
QUOTE = 240


def posting_text(posting: Dict[str, Any]) -> str:
    parts = [posting.get("title"), posting.get("description") or posting.get("raw_text")]
    parts += [str(r) for r in posting.get("requirements") or []]
    return "\n".join(str(p) for p in parts if p)


def sentences(text: str) -> List[str]:
    found = (part.strip(" \t-•*") for part in re.split(r"(?<=[.!؟?؛])\s+|\n+", text))
    return [part for part in found if part]


def _shorten(sentence: str, word: str) -> str:
    """A long sentence is cut around the word, never reworded."""
    if len(sentence) <= QUOTE:
        return sentence
    at = max(sentence.lower().find(word.lower()) - QUOTE // 2, 0)
    return sentence[at : at + QUOTE].strip()


def quote_for(posting: Dict[str, Any], word: str) -> Optional[str]:
    text = str(posting.get("description") or posting.get("raw_text") or "")
    for sentence in sentences(text):
        if mentions(sentence, word):
            return _shorten(sentence, word)
    listed = next((str(r) for r in posting.get("requirements") or [] if mentions(str(r), word)), None)
    return listed[:QUOTE] if listed else None


def find_evidence(posting: Dict[str, Any]) -> List[Dict[str, Any]]:
    """What can be said without a model, from the match already computed."""
    match = posting.get("match") or {}
    found: List[Dict[str, Any]] = []

    def add(side: str, about: str, name: Optional[str], quote: Optional[str]) -> None:
        if sum(1 for e in found if e["side"] == side) < PER_SIDE:
            found.append({"side": side, "about": about, "name": name, "quote": quote, "by": "rule"})

    for skill in match.get("matched") or []:
        add("for", "skill", skill, quote_for(posting, skill))
    if match.get("title") and posting.get("title"):
        add("for", "title", None, str(posting["title"])[:QUOTE])
    for skill in match.get("missing") or []:
        add("against", "skill", skill, quote_for(posting, skill))
    if not posting.get("salary_amount") and not posting.get("salary_max"):
        add("against", "no_pay", None, None)
    if not posting.get("requirements"):
        add("against", "no_skills", None, None)
    return found


def _plain(text: str) -> str:
    text = text.replace("ي", "ی").replace("ك", "ک").replace("\u200c", " ").lower()
    return re.sub(r"[\s«»\"'“”]+", " ", text).strip(" .،,:؛…")


def is_quote(posting: Dict[str, Any], quote: str) -> bool:
    """The words stand in the posting, apart from spacing, quotation marks and the letters' variants."""
    plain = _plain(quote)
    return len(plain) >= 6 and plain in _plain(posting_text(posting).replace("\n", " "))
