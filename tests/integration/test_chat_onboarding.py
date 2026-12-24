"""The onboarding conversation: kept in the database, saved only when the person confirms."""

from datetime import timedelta

import pytest
from jooya_api.models.seeker import Seeker
from py_common.db.session import utcnow
from py_common.rates import RateWindow
from support import add_seeker, agent_bearer, bearer, rows

ME = "usr_chat"
ANSWERS = [
    "سلام",
    "توسعه‌دهنده پایتون",
    "Python, FastAPI",
    "تهران، دورکاری",
    "۵۰ میلیون تومان",
    "اسنپ",
    "بله",
    "۱",
    "۲ تلگرام",
]


async def say(api, message, user=ME, **extra):
    body = {"message": message, **extra}
    answer = await api.post("/v1/chat/turns", json=body, headers=bearer(user))
    assert answer.status_code == 200, answer.text
    return answer.json()


async def test_the_whole_conversation(api, db):
    for message in ANSWERS:
        turn = await say(api, message)
    assert turn["is_complete"] is True, turn
    assert turn["summary_card"]["card_type"] == "onboarding_summary"
    [seeker] = await rows(db, Seeker)
    assert (seeker.status, seeker.criteria) == ("onboarding", None)  # nothing saved yet

    agent = await api.post("/v1/chat/confirm", json={}, headers=agent_bearer(ME))
    assert agent.status_code == 403
    done = await api.post("/v1/chat/confirm", json={"channel": "telegram"}, headers=bearer(ME))
    assert done.status_code == 200, done.text
    profile = (await api.get("/v1/seekers/me", headers=bearer(ME))).json()
    assert profile["status"] == "active"
    assert profile["criteria"]["target_roles"] == ["توسعه‌دهنده پایتون"]
    assert profile["criteria"]["min_salary"] == 500_000_000  # rials
    assert profile["autonomy_level"] == "act_with_approval"
    assert (profile["daily_cap"], profile["primary_channel"]) == (2, "telegram")
    assert profile["blocked_employers"][0]["is_current_employer"] is True
    again = await api.post("/v1/chat/confirm", json={}, headers=bearer(ME))
    assert again.status_code == 409


async def test_an_amount_without_a_unit_is_asked_again(api, db):
    for message in ANSWERS[:4]:
        turn = await say(api, message)
    assert turn["step"] == 4
    asked = await say(api, "50")
    assert asked["step"] == 4 and "واحد" in asked["reply_text"]
    assert (await say(api, ANSWERS[4]))["step"] == 5


async def test_two_people_do_not_share_a_conversation(api, db):
    await say(api, "سلام")
    await say(api, "طراح")
    other = await say(api, "سلام", user="usr_second")
    assert other["step"] == 1 and other["state"] == {}


async def test_an_old_conversation_starts_over(api, db):
    await say(api, "سلام")
    await say(api, "طراح")
    async with db() as session:
        seeker = (await rows(db, Seeker))[0]
        seeker = await session.get(Seeker, seeker.id)
        old = {**seeker.intake_state["dialog"], "at": (utcnow() - timedelta(days=8)).isoformat()}
        seeker.intake_state = {"dialog": old}
        await session.commit()
    assert (await say(api, "سلام"))["step"] == 1


async def test_a_forwarded_posting_is_scored(api, db):
    await add_seeker(db, ME)
    text = (
        "استخدام برنامه‌نویس پایتون\nشرکت: دیوار\nمهارت‌ها: Python, FastAPI, Docker\n"
        "ارسال رزومه به @divar_recruiter"
    )
    turn = await say(api, text, is_forwarded=True, channel="telegram")
    assert turn["summary_card"] is not None
    listed = await api.get("/v1/opportunities", headers=bearer(ME))
    assert len(listed.json()) == 1


@pytest.mark.parametrize(
    ("refuse", "transcript", "status"),
    [({}, "سلام", 200), ({}, "", 422), ({"/ai/": (503, "")}, "سلام", 503)],
)
async def test_voice_is_transcribed_by_core_or_not_at_all(
    api, db, core, refuse, transcript, status
):
    core.refuse, core.transcript = refuse, transcript
    files = {"file": ("v.ogg", b"OggS voice", "audio/ogg")}
    answer = await api.post("/v1/chat/voice", files=files, headers=bearer(ME))
    assert answer.status_code == status, answer.text
    if status == 200:
        assert answer.json()["transcript"] == "سلام"


@pytest.mark.parametrize(
    "transcript",
    [None, False, 27, ["سلام"], {"text": "سلام"}, "… ؟!", "🔇", pytest.param("a" * 20_001, id="long")],
)
async def test_invalid_voice_response_never_becomes_a_conversation(api, db, core, transcript):
    core.transcript = transcript
    files = {"file": ("v.ogg", b"OggS voice", "audio/ogg")}
    answer = await api.post("/v1/chat/voice", files=files, headers=bearer(ME))
    assert answer.status_code == 422
    assert await rows(db, Seeker) == []


async def test_disabled_voice_spends_no_quota(api, db, core, monkeypatch):
    monkeypatch.setenv("JOOYA_AI_ENABLED", "false")
    files = {"file": ("v.ogg", b"OggS voice", "audio/ogg")}
    answer = await api.post("/v1/chat/voice", files=files, headers=bearer(ME))
    assert answer.status_code == 503
    assert await rows(db, RateWindow) == []


async def test_empty_voice_is_refused_without_asking_core(api, db, core):
    files = {"file": ("v.ogg", b"", "audio/ogg")}
    answer = await api.post("/v1/chat/voice", files=files, headers=bearer(ME))
    assert answer.status_code == 422
    assert core.calls == []
