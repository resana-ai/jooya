from datetime import datetime
from typing import Annotated, Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, File, Form, UploadFile
from jooya_agent.hunt.external import Evaluation, evaluate_posting
from jooya_agent.hunt.service import failed_run, run_hunt
from jooya_agent.hunt.url_parser import JobUrlParser
from jooya_api.ai import AIUnavailable
from jooya_api.ai.answer import answer, describe
from jooya_api.models.seeker import Seeker
from jooya_api.services.seekers import AUTONOMY_LEVELS, find_seeker, save_profile
from jooya_apply.queue.purge import emergency_purge_seeker_queue, resume_seeker_operations
from py_common.core_auth import Principal, check_scope, require_person
from py_common.core_client import CoreError, ai_enabled
from py_common.db.deps import Db
from py_common.db.session import utcnow
from py_common.errors import JooyaException, problem
from py_common.rates import spend
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from jooya_chat.cards.forwarded_evaluation import (
    format_forwarded_evaluation_message,
    generate_forwarded_evaluation_card,
)
from jooya_chat.cards.onboarding_summary import (
    format_persian_number,
    generate_onboarding_summary_card,
)
from jooya_chat.intake.dialog import QUESTIONS, IntakeDialogEngine
from jooya_chat.turns.stop_gate import LexicalStopGate, normalize_command_text
from jooya_chat.turns.weekly import weekly_text
from jooya_chat.voice.transcriber import MAX_AUDIO_BYTES, MAX_TRANSCRIPT, VoiceTranscriptionAdapter

router = APIRouter(prefix="/v1/chat", tags=["Conversational Intake & Voice"])
dialog_engine = IntakeDialogEngine()

TOTAL = len(QUESTIONS)
SUMMARY_STEP = TOTAL + 1  # every question answered, waiting for the person to confirm the summary
CONFIRM_WORDS = {"تأیید", "تایید", "تأیید میکنم", "تایید میکنم", "بله", "confirm", "yes", "ok", "/confirm"}
HUNT_WORDS = {
    normalize_command_text(w)
    for w in ("/hunt", "hunt", "search now", "جست‌وجو کن", "جستجو کن", "دنبال شغل بگرد")
}
POSTING_WORDS = ("استخدام", "نیازمند", "مهارت", "شغل", "حقوق", "requirements", "hiring")
REPORT_WORDS = {"/report", "latest weekly report", "آخرین گزارش هفتگی"}

Speaker = Annotated[Principal, Depends(require_person("jooya.chat:write"))]


def transcriber() -> VoiceTranscriptionAdapter:
    return VoiceTranscriptionAdapter()


def job_pages() -> JobUrlParser:
    return JobUrlParser()


class PastTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., max_length=2000)


class TurnRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=MAX_TRANSCRIPT)
    channel: Literal["bale", "telegram", "web"] = "web"
    locale: Literal["fa", "en"] = "fa"
    reset: bool = False
    is_forwarded: bool = False
    channel_source: Optional[str] = Field(default=None, max_length=128)
    message_id: Optional[str] = Field(default=None, max_length=64)
    history: List[PastTurn] = Field(
        default_factory=list, max_length=8, description="The last turns, for a free question."
    )


class ConfirmRequest(BaseModel):
    locale: Literal["fa", "en"] = "fa"
    channel: Literal["bale", "telegram", "web"] = "web"


class TurnResponse(BaseModel):
    step: int
    total_steps: int = TOTAL
    reply_text: str
    is_complete: bool
    summary_card: Optional[Dict[str, Any]] = None
    state: Dict[str, Any] = Field(default_factory=dict)
    transcript: Optional[str] = None
    by_model: bool = Field(default=False, description="A model wrote reply_text; it may be wrong.")


def _say(locale: str, fa: str, en: str) -> str:
    return fa if locale == "fa" else en


def _dialog(seeker: Optional[Seeker]) -> Dict[str, Any]:
    """The unfinished onboarding: ``{step, state, at}``. It lives on the person's row, so any server
    can take the next turn."""
    return dict((seeker.intake_state or {}).get("dialog") or {}) if seeker else {}


def _reply(
    text: str,
    dialog: Dict[str, Any],
    *,
    complete: bool = False,
    card: Optional[Dict[str, Any]] = None,
) -> TurnResponse:
    return TurnResponse(
        step=min(dialog.get("step", 0), TOTAL),
        reply_text=text,
        is_complete=complete,
        summary_card=card,
        state=dialog.get("state", {}),
    )


def _in_time(dialog: Dict[str, Any]) -> bool:
    if not dialog:
        return False
    at = datetime.fromisoformat(dialog["at"])
    return dialog_engine.should_resume(at, min(dialog["step"], TOTAL))


def _profile(state: Dict[str, Any]) -> Dict[str, Any]:
    """The collected answers in the shape the profile service saves."""
    names: List[str] = state.get("blocked_employers", [])
    current = bool(state.get("is_current_employer")) and len(names) == 1
    blocked = []
    for name in names:
        is_domain = "." in name and " " not in name
        blocked.append(
            {
                "employer_name": name.split(".")[0] if is_domain else name,
                "domains": [name.lower()] if is_domain else [],
                "is_current_employer": current,
            }
        )
    return {
        "target_roles": state["target_roles"],
        "skills": state.get("skills", []),
        "min_salary": state.get("min_salary"),
        "salary_currency": "IRR",
        "cities": state.get("cities", []),
        "remote_preference": state.get("remote_preference", "any"),
        "autonomy_level": state.get("autonomy_level", AUTONOMY_LEVELS[0]),
        "daily_cap": state.get("daily_cap", 3),
        "primary_channel": state.get("primary_channel", "web"),
        "blocked_employers": blocked,
    }


async def _activate(
    session: AsyncSession, person: Principal, dialog: Dict[str, Any], *, channel: str, locale: str
) -> TurnResponse:
    if not person.is_human:
        raise problem(
            403, "person-required", "Person Required", "Only the person can confirm their own profile."
        )
    seeker = await save_profile(session, person, _profile(dialog["state"]), channel=channel)
    text = (
        _say(
            locale,
            "اطلاعات شما ذخیره شد، ولی جویا هنوز متوقف است. برای شروع، /resume را بفرستید.",
            "Your profile is saved, but Jooya is still paused. Send /resume to start.",
        )
        if seeker.status == "paused"
        else _say(
            locale,
            "اطلاعات شما ذخیره شد. از حالا جویا فرصت‌ها را پیدا می‌کند و پیش از هر ارسال از شما تأیید می‌گیرد.",
            "Your profile is saved. Jooya will look for openings and ask you before sending anything.",
        )
    )
    return _reply(text, {"step": TOTAL, "state": dialog["state"]}, complete=True)


async def _stop(session: AsyncSession, person: Principal, req: TurnRequest) -> TurnResponse:
    seeker = await find_seeker(session, person.sub)
    if seeker is None or seeker.status == "onboarding":
        text = _say(
            req.locale,
            "جویا هنوز کاری را شروع نکرده و چیزی برای متوقف کردن نیست.",
            "Jooya has not started any work yet; there is nothing to stop.",
        )
        return _reply(text, _dialog(seeker))
    await emergency_purge_seeker_queue(
        session,
        seeker.id,
        actor="user" if person.is_human else "agent",
        channel=req.channel,
        reason="chat_stop",
    )
    return _reply(LexicalStopGate.get_stop_acknowledgment(locale=req.locale), _dialog(seeker))


def _posting_card(result: Evaluation, locale: str) -> TurnResponse:
    data = {
        "title": result.posting["title"],
        "company_name": result.posting["company_name"],
        "match_score": result.match_score,
        "strengths": result.strengths,
        "gaps": result.gaps,
        "requirements": result.posting["requirements"],
        "city": result.posting["city"],
        "remote_type": result.posting["remote_type"],
        "has_personal_contact": result.contact.has_personal_contact,
        "primary_contact": result.contact.primary_personal_contact,
        "recommended_channel": result.recommended_channel,
        "refusal_reason": result.contact.refusal_reason,
        "opportunity_id": result.opportunity.id if result.opportunity else None,
    }
    text = format_forwarded_evaluation_message(data, locale=locale)
    if result.blocked_employer:
        text = _say(
            locale,
            "این کارفرما در فهرست مسدودهای شماست؛ جویا برای آن درخواستی آماده نمی‌کند.",
            "This employer is on your blocked list; Jooya will not prepare an application.",
        )
        return _reply(text, {})
    return _reply(text, {}, card=generate_forwarded_evaluation_card(data, locale=locale))


def _too_often(locale: str) -> str:
    return _say(
        locale,
        "در یک ساعت گذشته درخواست‌های زیادی فرستاده‌اید. کمی بعد دوباره امتحان کنید.",
        "You sent many requests in the last hour. Try again later.",
    )


async def _hunt(session: AsyncSession, seeker: Seeker, locale: str) -> TurnResponse:
    done = {"step": TOTAL, "state": {}}
    try:
        outcome = await run_hunt(session, seeker)
    except JooyaException as exc:
        if exc.status_code == 429:
            return _reply(_too_often(locale), done, complete=True)
        return _reply(_say(locale, "جویا متوقف است؛ اول /resume را بفرستید.", "Jooya is paused; send /resume first."), done, complete=True)
    except CoreError:
        session.add(failed_run(seeker, "on_demand"))
        text = _say(
            locale,
            "جست‌وجوی شغل رسانا الان جواب نمی‌دهد. کمی بعد دوباره امتحان کنید.",
            "Resana's job search is not answering. Try again in a while.",
        )
        return _reply(text, done, complete=True)
    looked, fits, new = (
        outcome.run.postings_evaluated,
        len(outcome.matches),
        outcome.run.opportunities_found,
    )
    text = _say(
        locale,
        f"{format_persian_number(looked)} آگهی را دیدم؛ {format_persian_number(fits)} مورد به شرط‌های "
        f"شما می‌خورد و {format_persian_number(new)} مورد جدید است.",
        f"I looked at {looked} postings; {fits} fit what you want and {new} are new.",
    )
    card = {
        "card_type": "hunt_result",
        "opportunities": [
            {
                "id": str(o.id),
                "title": o.title,
                "company_name": o.company_name,
                "match_score": o.match_score,
            }
            for o in outcome.matches[:5]
        ],
    }
    return _reply(text, done, complete=True, card=card)


async def _answer(session: AsyncSession, seeker: Seeker, req: TurnRequest) -> TurnResponse:
    """A question that is no command and no posting. A model answers it from the person's own data."""
    person_id = seeker.user_id
    data = await describe(session, seeker)
    done = {"step": TOTAL, "state": {}}
    try:
        await spend(session, person_id, "ai")  # commits: a stop must never wait for a model
    except JooyaException:
        return _reply(_too_often(req.locale), done, complete=True)
    try:
        text = await answer(data, req.message, [t.model_dump() for t in req.history], req.locale)
    except AIUnavailable:
        text = _say(
            req.locale,
            "الان نمی‌توانم به این سؤال جواب بدهم. آگهی یا آدرس آن را بفرستید تا بررسی‌اش کنم، یا /hunt را برای جست‌وجوی جدید بفرستید.",
            "I cannot answer free questions right now. Send a job posting or its address to have it scored, or /hunt to search now.",
        )
        return _reply(text, done, complete=True)
    return _reply(text, done, complete=True).model_copy(update={"by_model": True})


async def handle_turn(
    req: TurnRequest, person: Principal, session: AsyncSession, parser: JobUrlParser
) -> TurnResponse:
    message = req.message.strip()

    # 0. The emergency brake comes before everything else.
    if LexicalStopGate.is_stop_command(message):
        return await _stop(session, person, req)

    seeker = await find_seeker(session, person.sub, lock=True)
    dialog = _dialog(seeker)
    if seeker is not None and seeker.status == "paused" and LexicalStopGate.is_resume_command(message):
        if not person.is_human:
            raise problem(
                403, "person-required", "Person Required", "Only the person can resume Jooya."
            )
        await resume_seeker_operations(session, seeker.id, channel=req.channel)
        return _reply(LexicalStopGate.get_resume_acknowledgment(locale=req.locale), dialog)

    # 1. A forwarded posting or a job page (User Story 6)
    answering = _in_time(dialog) and not req.reset
    is_url = message.startswith(("http://", "https://")) and len(message.split()) == 1
    looks_like_posting = len(message) > 60 and any(k in message.lower() for k in POSTING_WORDS)
    if is_url or req.is_forwarded or (looks_like_posting and not answering):
        if seeker is not None and seeker.criteria is not None:
            try:
                result = await evaluate_posting(
                    session,
                    seeker,
                    url=message if is_url else None,
                    text=None if is_url else message,
                    platform=req.channel,
                    channel_source=req.channel_source,
                    message_id=req.message_id,
                    parser=parser,
                )
            except JooyaException as exc:
                often = exc.status_code == 429
                return _reply(_too_often(req.locale) if often else str(exc.detail), dialog)
            return _posting_card(result, req.locale)
        if is_url or req.is_forwarded:
            text = _say(
                req.locale,
                "برای بررسی این آگهی، اول باید بدانم دنبال چه شغلی هستید و چه مهارت‌هایی دارید.",
                "To evaluate this posting I first need to know your target role and skills.",
            )
            question = dialog_engine.get_question(dialog.get("step", 0), req.locale)
            return _reply(f"{text}\n\n{question}" if question else text, dialog)

    # 2. The summary waits for the person's confirmation.
    if answering and dialog["step"] == SUMMARY_STEP:
        if normalize_command_text(message) in {normalize_command_text(w) for w in CONFIRM_WORDS}:
            return await _activate(session, person, dialog, channel=req.channel, locale=req.locale)
        text = _say(
            req.locale,
            "برای ذخیره، «تأیید» را بفرستید یا گفت‌وگو را از نو شروع کنید.",
            "Send 'confirm' to save, or start over.",
        )
        card = generate_onboarding_summary_card(dialog["state"], locale=req.locale)
        return _reply(text, dialog, complete=True, card=card)

    if seeker is not None and seeker.criteria is not None and not answering and not req.reset:
        command = normalize_command_text(message)
        if command in HUNT_WORDS:
            return await _hunt(session, seeker, req.locale)
        if command.rstrip("؟") in REPORT_WORDS:
            # Chat also requires the permission used by the weekly reports page.
            check_scope(person, "jooya.applications:read")
            if not person.is_human:
                raise problem(403, "person-required", "Person Required", "Open your own reports.")
            body = await weekly_text(session, seeker.id, req.locale)
            return _reply(body, {"step": TOTAL, "state": {"source": "weekly_report"}}, complete=True)
        return await _answer(session, seeker, req)

    # 3. The next onboarding question
    step: int = dialog["step"] if answering else 0
    known: Dict[str, Any] = dialog["state"] if answering else {}
    next_step, state, text, complete = dialog_engine.process_turn(
        current_step=step, user_input=message, current_state=known, locale=req.locale
    )
    if seeker is None:
        seeker = Seeker(
            user_id=person.sub, status="onboarding", primary_channel=req.channel, intake_state={}
        )
        session.add(seeker)
    dialog = {"step": next_step, "state": state, "at": utcnow().isoformat()}
    seeker.intake_state = {**(seeker.intake_state or {}), "dialog": dialog}
    seeker.last_interaction_at = utcnow()
    if seeker.status == "onboarding":
        seeker.intake_step = min(next_step, TOTAL)
    await session.flush()
    summary = generate_onboarding_summary_card(state, locale=req.locale) if complete else None
    return _reply(text, dialog, complete=complete, card=summary)


@router.post("/turns", response_model=TurnResponse)
async def process_chat_turn(
    req: TurnRequest,
    person: Speaker,
    session: Db,
    parser: Annotated[JobUrlParser, Depends(job_pages)],
) -> Any:
    """
    One chat turn: stop, resume and hunt commands, a forwarded posting or job address, the next of the
    eight onboarding questions (kept for 7 days), or a free question for a model. Nothing is saved to the profile before the person
    confirms the summary card.
    """
    return await handle_turn(req, person, session, parser)


@router.post("/confirm", response_model=TurnResponse)
async def confirm_onboarding(req: ConfirmRequest, person: Speaker, session: Db) -> Any:
    """The summary card's confirm button: save the answers as the person's profile."""
    dialog = _dialog(await find_seeker(session, person.sub, lock=True))
    if not _in_time(dialog) or dialog["step"] != SUMMARY_STEP:
        raise problem(
            409, "nothing-to-confirm", "Nothing To Confirm", "Answer Jooya's questions first."
        )
    return await _activate(session, person, dialog, channel=req.channel, locale=req.locale)


@router.post("/voice", response_model=TurnResponse)
async def process_voice_turn(
    person: Speaker,
    session: Db,
    parser: Annotated[JobUrlParser, Depends(job_pages)],
    voice: Annotated[VoiceTranscriptionAdapter, Depends(transcriber)],
    file: Annotated[UploadFile, File()],
    channel: Annotated[Literal["bale", "telegram", "web"], Form()] = "web",
    locale: Annotated[Literal["fa", "en"], Form()] = "fa",
) -> Any:
    """A voice note: Resana Core turns it into text, which is then handled like a written message."""
    if not ai_enabled():
        raise problem(503, "ai-disabled", "Voice Input Disabled", "Please type your message.")
    await spend(session, person.sub, "ai")
    text = await voice.transcribe(
        audio_content=await file.read(MAX_AUDIO_BYTES + 1),
        mime_type=file.content_type or "audio/ogg",
        language=locale,
    )
    turn = await handle_turn(
        TurnRequest(message=text, channel=channel, locale=locale), person, session, parser
    )
    return turn.model_copy(update={"transcript": text})
