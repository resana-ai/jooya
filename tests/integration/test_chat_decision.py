"""Approve and Reject pressed in the person's verified chat: Core signs one press, Jooya decides."""

import time

import pytest
from jooya_api.models.action_ledger import ActionLedger
from jooya_api.models.seeker import Seeker
from jooya_api.routes import approvals
from jooya_apply.models.approval_card import ApprovalCard
from jooya_apply.models.package import ApplicationPackage
from jooya_apply.models.submission import ApplicationSubmission
from py_common.db.session import session_scope
from sqlalchemy import update
from support import (
    OTHER_KEY,
    add_opportunity,
    add_seeker,
    agent_bearer,
    approve,
    bearer,
    rows,
)

ME, OTHER = "usr_me", "usr_other"


async def waiting(api, db, **values):
    """An application waiting for the person, and what Core read before it showed the buttons."""
    opp = await add_opportunity(db, await add_seeker(db, ME), **values)
    made = await api.post(f"/v1/opportunities/{opp}/prepare", headers=bearer(ME))
    card = made.json()["approval_card_id"]
    shown = await api.get(f"/v1/approvals/{card}/summary", headers=agent_bearer(ME))
    return card, shown.json()


def signed(card, confirm, /, sub=ME, decision="approved", scope="", **changes):
    """The token Core makes for one press."""
    now = int(time.time())
    claims = {
        "aud": ["jooya"],
        "exp": now + 120,
        "jti": f"press_{time.monotonic_ns()}",
        "token_type": "chat_decision",
        "approval_id": card,
        "version": confirm,
        "decision": decision,
        "via": "telegram",
        **changes,
    }
    return bearer(sub, scope, **claims)


async def press(api, card, headers, *, path=None):
    return await api.post(f"/v1/approvals/{path or card}/chat-decision", headers=headers)


async def nothing_happened(db, core, decision="pending"):
    assert [c.decision for c in await rows(db, ApprovalCard)] == [decision]
    assert core.called("POST", "/applications") == [] and core.called("POST", "/grants") == []


def refused(got, status, code):
    assert (got.status_code, got.json()["type"].rsplit("/", 1)[-1]) == (status, code)


async def test_a_yes_in_the_chat_sends_exactly_what_was_shown(api, db, core):
    card, shown = await waiting(api, db)
    assert shown["chat_choices"] == ["approve", "reject"]
    assert [d["en"] for d in shown["documents"]] == ["Letter", "The résumé in your Resana account"]
    assert shown["job_title"] and shown["company_name"] == "digikala" and shown["shares"]
    done = await press(api, card, signed(card, shown["confirm"]))
    assert done.status_code == 200 and done.json()["status"] == "submitted"
    [sent] = core.called("POST", "/applications")
    assert sent["note"] == shown["text"]
    [entry] = [e for e in await rows(db, ActionLedger) if e.action_type == "submission_approved"]
    assert entry.actor == "user" and entry.details["chat"] == "telegram"


async def test_a_no_in_the_chat_sends_nothing(api, db, core):
    card, shown = await waiting(api, db)
    done = await press(api, card, signed(card, shown["confirm"], decision="rejected", via="bale"))
    assert done.status_code == 200 and done.json()["status"] == "cancelled"
    await nothing_happened(db, core, "rejected")


@pytest.mark.parametrize(
    "changes",
    [
        {"key": OTHER_KEY},
        {"exp": int(time.time()) - 5},
        {"exp": int(time.time()) + 3600},
        {"aud": "resana"},
        {"aud": ["vitrin"]},
        {"token_type": "exchanged"},
        {"act": {"sub": "resana-core"}},
        {"decision": "edited"},
        {"via": "email"},
        {"jti": ""},
        {"version": None},
    ],
)
async def test_only_cores_own_short_press_counts(api, db, core, changes):
    card, shown = await waiting(api, db)
    assert (await press(api, card, signed(card, shown["confirm"], **changes))).status_code == 401
    await nothing_happened(db, core)


async def test_a_sign_in_is_no_press_and_a_press_is_no_sign_in(api, db, core):
    card, shown = await waiting(api, db)
    assert (await api.post(f"/v1/approvals/{card}/chat-decision")).status_code == 401
    for headers in (bearer(ME), agent_bearer(ME)):
        assert (await press(api, card, headers)).status_code == 401
    token = signed(card, shown["confirm"], scope="jooya.approvals:write jooya.approvals:read")
    body = {"decision": "approved", "confirm": shown["confirm"]}
    assert (await api.post(f"/v1/approvals/{card}/decision", json=body, headers=token)).status_code == 401
    for path in ("/v1/me", f"/v1/approvals/{card}/summary", "/v1/approvals/pending"):
        assert (await api.get(path, headers=token)).status_code == 401
    await nothing_happened(db, core)


async def test_a_press_from_another_account_finds_nothing(api, db, core):
    card, shown = await waiting(api, db)
    refused(await press(api, card, signed(card, shown["confirm"], sub=OTHER)), 404, "not-found")
    await add_seeker(db, OTHER)
    refused(await press(api, card, signed(card, shown["confirm"], sub=OTHER)), 404, "not-found")
    await nothing_happened(db, core)


async def test_a_press_for_another_approval_is_refused(api, db, core):
    card, shown = await waiting(api, db)
    other = "00000000-0000-4000-8000-000000000001"
    got = await press(api, card, signed(other, shown["confirm"]))
    refused(got, 403, "decision-mismatch")
    await nothing_happened(db, core)


async def test_a_press_counts_once(api, db, core):
    card, shown = await waiting(api, db)
    same = signed(card, shown["confirm"])
    assert (await press(api, card, same)).status_code == 200
    refused(await press(api, card, same), 409, "button-used")
    refused(await press(api, card, signed(card, shown["confirm"])), 409, "already-decided")
    assert len(core.called("POST", "/applications")) == 1


@pytest.mark.parametrize("decision", ["approved", "rejected"])
@pytest.mark.parametrize("change", ["letter", "recipient", "job", "employer"])
async def test_what_changed_since_is_decided_in_jooya(api, db, core, change, decision):
    from jooya_agent.models.opportunity import Opportunity

    card, shown = await waiting(api, db)
    what = {
        "letter": update(ApplicationPackage).values(cover_letter="Another text"),
        "recipient": update(ApplicationSubmission).values(recipient="hr@else.test"),
        "job": update(Opportunity).values(title="Another job"),
        "employer": update(Opportunity).values(company_name="another"),
    }[change]
    async with session_scope() as session:
        await session.execute(what)
    headers = signed(card, shown["confirm"], decision=decision)
    refused(await press(api, card, headers), 409, "text-changed")
    refused(await press(api, card, headers), 409, "button-used")  # a refused press is used too
    await nothing_happened(db, core)


async def test_open_questions_of_the_employer_are_answered_in_jooya(api, db, core):
    card, _ = await waiting(api, db)
    asked = {"questions": ["When can you start?"]}
    await api.post(f"/v1/approvals/{card}/answers", json=asked, headers=bearer(ME))
    now = (await api.get(f"/v1/approvals/{card}/summary", headers=bearer(ME))).json()
    assert now["chat_choices"] == ["reject"]
    refused(await press(api, card, signed(card, now["confirm"])), 409, "open-jooya")
    await nothing_happened(db, core)


async def test_what_the_person_sends_themselves_is_approved_in_jooya(api, db, core):
    card, shown = await waiting(api, db, source="url_paste", org_id=None, job_url="https://jobs.test/1")
    assert shown["chat_choices"] == ["reject"]
    refused(await press(api, card, signed(card, shown["confirm"])), 409, "open-jooya")
    await nothing_happened(db, core)


@pytest.mark.parametrize(
    ("values", "status", "code"),
    [({"status": "paused"}, 423, "jooya-paused"), ({"daily_cap": 0}, 422, "daily-cap-reached")],
)
async def test_jooyas_own_rules_hold_in_the_chat(api, db, core, values, status, code):
    card, shown = await waiting(api, db)
    async with session_scope() as session:
        await session.execute(update(Seeker).values(**values))
    refused(await press(api, card, signed(card, shown["confirm"])), status, code)
    await nothing_happened(db, core)


async def test_a_crash_while_sending_keeps_the_yes(api, db, core, monkeypatch):
    card, _ = await waiting(api, db)

    async def crash(*args, **kwargs):
        raise RuntimeError("gone")

    monkeypatch.setattr(approvals, "send_submission", crash)
    done = await approve(api, card, ME)
    assert done.status_code == 200 and done.json()["status"] == "queued"
    assert done.json()["decision"] == "approved" and not done.json()["dispatched"]
