"""The text of an application: the letter and the answers to the form's questions.

The person approves exactly one text. Its digest is kept on the card, and a text that is no longer that
one is not sent."""

import hashlib
from typing import Any, Dict, List, Literal, Optional, Sequence

from jooya_agent.models.opportunity import Opportunity
from py_common.errors import problem

from jooya_apply.models.approval_card import ApprovalCard
from jooya_apply.models.package import ApplicationPackage
from jooya_apply.models.submission import ApplicationSubmission

NOTE_LIMIT = 2000  # what Core accepts as an application's note
MAX_QUESTIONS = 10
MAX_ANSWER = 1000


def sent_answers(answers: Optional[Sequence[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    return [a for a in answers or [] if a.get("send") and str(a.get("answer") or "").strip()]


def kit_text(letter: str, answers: Optional[Sequence[Dict[str, Any]]]) -> str:
    parts = [letter.strip()]
    parts += [f"{a['question']}\n{str(a['answer']).strip()}" for a in sent_answers(answers)]
    return "\n\n".join(parts)


def digest_of(package: ApplicationPackage) -> str:
    text = kit_text(package.cover_letter, package.answers)
    if (package.resume_asset_id or "").startswith("core:"):
        # Include the reviewed file version in the seal, including a review of no résumé.
        text = f"{package.resume_asset_id}\x00{text}"
    return hashlib.sha256(text.encode()).hexdigest()


def confirm_code(
    card: ApprovalCard, submission: Optional[ApplicationSubmission], text: str, opp: Opportunity
) -> str:
    """Names one yes: this card, this job, this recipient and exactly this text. If any of them changes the code
    does too, and since a card is decided once, the code works once."""
    recipient = f"{submission.channel}:{submission.recipient or ''}" if submission else ""
    job = [opp.org_id or "", opp.job_posting_id, opp.company_name, opp.title]
    parts = [str(card.id), card.kind, recipient, *job, text]
    return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()[:32]


def chat_choices(
    card: ApprovalCard, package: ApplicationPackage, submission: Optional[ApplicationSubmission]
) -> List[Literal["approve", "reject"]]:
    """What a button in the person's chat may do. A yes there has to be the whole step: what the person
    sends themselves, or an application with the employer's questions, is finished in Jooya."""
    if card.kind != "application" or card.decision != "pending" or submission is None:
        return []
    whole = submission.channel == "resana_apply" and not package.answers
    return ["approve", "reject"] if whole else ["reject"]


def text_of(card: ApprovalCard, package: ApplicationPackage) -> str:
    """What would go out if the person said yes now."""
    if card.kind == "followup":
        return (card.edited_payload or "").strip()
    return kit_text(package.cover_letter, package.answers)


def choose_answers(package: ApplicationPackage, chosen: Optional[Dict[str, str]]) -> None:
    """Keep the answers the person approved, in their words; the others stay out of the application."""
    known = {str(a["id"]) for a in package.answers or []}
    if chosen and set(chosen) - known:
        raise problem(
            409, "text-changed", "Text Changed", "The questions changed. Read the application again."
        )
    package.answers = [
        {
            **a,
            "answer": (chosen or {}).get(str(a["id"]), a.get("answer") or "").strip(),
            "send": str(a["id"]) in (chosen or {}),
        }
        for a in package.answers or []
    ] or None


def refuse_if_too_long(package: ApplicationPackage) -> None:
    size = len(kit_text(package.cover_letter, package.answers))
    if size > NOTE_LIMIT:
        raise problem(
            422,
            "kit-too-long",
            "Application Too Long",
            f"The letter and the answers have {size} characters; {NOTE_LIMIT} can be sent.",
        )
