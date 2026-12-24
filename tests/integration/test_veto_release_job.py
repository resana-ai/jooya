"""The sending worker (T056 [US5]) against a real database and a stand-in for Core.

An application goes out only with the person's recorded approval, after its cancel window, and only if
every rule still holds at that moment."""

from datetime import timedelta

import pytest
from jooya_agent.models.opportunity import Opportunity
from jooya_api.models.blocked_employer import BlockedEmployer
from jooya_api.models.seeker import Seeker
from jooya_apply.models.approval_card import ApprovalCard
from jooya_apply.models.submission import ApplicationSubmission
from jooya_apply.queue.purge import emergency_purge_seeker_queue
from jooya_apply.queue.veto_worker import (
    POLL_INTERVAL_SECONDS,
    run_release_tick,
    withdraw_unused_consents,
)
from jooya_apply.service import APPROVAL_LIFETIME, decide, prepare_application
from py_common.db.session import utcnow
from py_common.events.outbox import OutboxEvent
from sqlalchemy import update
from support import add_opportunity, add_seeker, rows

USER = "usr_release"


async def approve(db, seeker_id, name="digikala", hours=2):
    """Prepared, then approved by the person with a cancel window."""
    opp_id = await add_opportunity(db, seeker_id, name)
    async with db() as session:
        seeker = await session.get(Seeker, seeker_id)
        opp = await session.get(Opportunity, opp_id)
        card, _ = await prepare_application(session, seeker, opp)
        _, submission = await decide(
            session, seeker, card.id, approve=True, decided_by=USER, cancel_window_hours=hours
        )
        await session.commit()
        return submission.id


async def state(db, submission_id):
    async with db() as session:
        found = await session.get(ApplicationSubmission, submission_id)
        return found.status, found.status_reason


async def change(db, model, **values):
    async with db() as session:
        await session.execute(update(model).values(**values))
        await session.commit()


def after(hours=3):
    return utcnow() + timedelta(hours=hours)


def test_poll_interval_is_60_seconds():
    """Spec requires 'every 60 seconds'."""
    assert POLL_INTERVAL_SECONDS == 60


async def test_empty_tick_returns_zero_stats(db):
    assert await run_release_tick() == {
        "processed": 0,
        "dispatched": 0,
        "cancelled": 0,
        "waiting": 0,
    }


async def test_nothing_leaves_before_the_window_ends(db, core):
    submission = await approve(db, await add_seeker(db, USER))
    assert (await run_release_tick())["processed"] == 0
    assert await state(db, submission) == ("veto_window", None)
    assert core.called("POST", "/applications") == []


async def test_sent_once_after_the_window(db, core):
    submission = await approve(db, await add_seeker(db, USER))
    assert (await run_release_tick(now=after()))["dispatched"] == 1
    assert await state(db, submission) == ("submitted", None)
    assert (await run_release_tick(now=after()))["processed"] == 0
    assert len(core.called("POST", "/applications")) == 1
    types = [e.event_type for e in await rows(db, OutboxEvent)]
    assert types == ["jooya.application.prepared", "jooya.application.submitted"]


@pytest.mark.parametrize(
    ("model", "values", "reason"),
    [
        (ApprovalCard, {"decision": "pending"}, "no_recorded_approval"),
        (ApprovalCard, {"decided_by": "usr_somebody_else"}, "no_recorded_approval"),
        (ApprovalCard, {"decided_by": None}, "no_recorded_approval"),
        (Seeker, {"status": "paused"}, "seeker_not_active:status=paused"),
        (Seeker, {"daily_cap": 0}, "daily_cap_reached:cap=0"),
        (Opportunity, {"status": "closed"}, "opportunity_status_ineligible:status=closed"),
    ],
)
async def test_every_rule_is_checked_again_before_sending(db, core, model, values, reason):
    submission = await approve(db, await add_seeker(db, USER))
    await change(db, model, **values)
    stats = await run_release_tick(now=after())
    assert (stats["dispatched"], stats["cancelled"]) == (0, 1)
    assert await state(db, submission) == ("cancelled", reason)
    assert core.called("POST", "/grants") == core.called("POST", "/applications") == []


async def test_an_employer_blocked_meanwhile_gets_nothing(db, core):
    seeker_id = await add_seeker(db, USER)
    submission = await approve(db, seeker_id)
    async with db() as session:
        session.add(
            BlockedEmployer(
                seeker_id=seeker_id, employer_name="Digikala", normalized_name="digikala", domains=[]
            )
        )
        await session.commit()
    await run_release_tick(now=after())
    assert await state(db, submission) == ("cancelled", "employer_now_blocked")
    assert core.called("POST", "/applications") == []


async def test_kill_switch_stops_everybody(db, core, monkeypatch):
    submission = await approve(db, await add_seeker(db, USER))
    monkeypatch.setenv("JOOYA_KILL_SWITCH", "1")
    assert (await run_release_tick(now=after()))["cancelled"] == 1
    assert await state(db, submission) == ("cancelled", "global_kill_switch_active")
    assert core.called("POST", "/applications") == []


async def test_a_pause_stops_what_is_waiting_for_good(db, core):
    """Resuming does not bring a cancelled application back."""
    seeker_id = await add_seeker(db, USER)
    submission = await approve(db, seeker_id)
    async with db() as session:
        result = await emergency_purge_seeker_queue(session, seeker_id)
        await session.commit()
    assert result.cancelled_submissions_count == 1
    await change(db, Seeker, status="active")
    assert (await run_release_tick(now=after()))["processed"] == 0
    assert await state(db, submission) == ("cancelled", "emergency_stopped")
    assert core.called("POST", "/applications") == []


async def test_a_core_failure_keeps_the_application_and_repeats_with_the_same_key(db, core):
    submission = await approve(db, await add_seeker(db, USER))
    core.refuse["/applications"] = (503, "upstream_unavailable")
    assert (await run_release_tick(now=after()))["waiting"] == 1
    assert await state(db, submission) == ("queued", "core_unavailable")
    core.refuse.clear()
    assert (await run_release_tick(now=after()))["dispatched"] == 1
    assert list(core.applications) == [f"jooya-application-{submission}"]
    assert len(core.called("POST", "/grants")) == 1  # the consent of the first try is used again


async def test_an_old_approval_is_not_used_any_more(db, core):
    submission = await approve(db, await add_seeker(db, USER))
    later = utcnow() + APPROVAL_LIFETIME + timedelta(hours=1)
    await run_release_tick(now=later)
    assert await state(db, submission) == ("cancelled", "approval_expired")
    assert core.called("POST", "/applications") == []


async def test_an_employer_without_jooya_leaves_it_to_the_person(db, core):
    submission = await approve(db, await add_seeker(db, USER))
    core.refuse["/grants"] = (403, "org_not_installed")
    await run_release_tick(now=after())
    assert await state(db, submission) == ("awaiting_user", "org_not_installed")


async def test_a_refused_application_withdraws_its_consent(db, core):
    submission = await approve(db, await add_seeker(db, USER))
    core.refuse["/applications"] = (409, "job_not_open")
    await run_release_tick(now=after())
    assert await state(db, submission) == ("failed", "job_not_open")
    assert await withdraw_unused_consents() == 1
    assert len(core.called("DELETE", "/grants/grant_1")) == 1
    assert await withdraw_unused_consents() == 0


async def test_one_bad_application_does_not_hold_back_the_next(db, core):
    seeker_id = await add_seeker(db, USER)
    bad = await approve(db, seeker_id, "digikala")
    good = await approve(db, seeker_id, "divar")
    async with db() as session:
        await session.execute(
            update(ApprovalCard).where(ApprovalCard.submission_id == bad).values(decision="pending")
        )
        await session.commit()
    stats = await run_release_tick(now=after())
    assert (stats["processed"], stats["dispatched"], stats["cancelled"]) == (2, 1, 1)
    assert (await state(db, good))[0] == "submitted"
