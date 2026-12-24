"""Bulk Undo belongs to the person who clicked it, and must preserve later work."""

import uuid
from datetime import timedelta

import pytest
from jooya_agent.models.opportunity import Opportunity
from jooya_api.models.action_ledger import ActionLedger
from jooya_api.models.rule import SeekerRule
from py_common.db.session import aware, utcnow
from support import add_opportunity, add_seeker, agent_bearer, bearer, rows

PATH = "/v1/opportunities/several"
ME, OTHER = "usr_learner", "usr_another"


async def decide(api, ids, decision="save", auth=None, **fields):
    result = await api.post(
        PATH, headers=auth or bearer(ME),
        json={"ids": [str(key) for key in ids], "decision": decision, **fields},
    )
    assert result.status_code == 200, result.text
    return result.json()


async def activity(api, auth=None):
    result = await api.get("/v1/activity", headers=auth or bearer(ME))
    assert result.status_code == 200
    return result.json()


async def test_distinct_reasons_survive_undo_without_exposing_private_history(api, db):
    seeker = await add_seeker(db, ME)
    await add_seeker(db, OTHER)
    ids = [
        await add_opportunity(db, seeker, reason, status="dismissed", dismiss_reason=reason)
        for reason in ("low_salary", "wrong_role", "wrong_place")
    ]
    already = await add_opportunity(db, seeker, "before", status="saved")
    result = await decide(api, [*ids, already, ids[0]])
    assert set(result["changed"]) == {str(key) for key in ids} and result["left"] == 1
    receipt = result["undo_id"]
    assert receipt
    async with db() as session:
        entry = await session.get(ActionLedger, uuid.UUID(receipt))
        versions = entry.details["_bulk_restore"]["versions"]
        assert versions == {
            str(o.id): aware(o.updated_at).isoformat(timespec="microseconds")
            for o in await rows(db, Opportunity)
            if o.id in ids
        }
    url = f"{PATH}/{receipt}/undo"
    for auth, expected in (
        (bearer(OTHER), 404),
        (agent_bearer(ME), 403),
        (bearer(ME, "jooya.opportunities:read"), 403),
    ):
        assert (await api.post(url, headers=auth)).status_code == expected
    assert {o.status for o in await rows(db, Opportunity)} == {"saved"}
    for auth, allowed in (
        (bearer(ME), True),
        (agent_bearer(ME), False),
        (bearer(ME, "jooya.applications:read"), False),
    ):
        entry, = await activity(api, auth)
        assert entry["details"] == {"count": 3}
        assert entry["can_undo"] is allowed
    backed = await api.post(url, headers=bearer(ME))
    assert backed.status_code == 200 and set(backed.json()["changed"]) == set(result["changed"])
    for opening in await rows(db, Opportunity):
        expected = ("saved", None) if opening.id == already else ("dismissed", opening.company_name)
        assert (opening.status, opening.dismiss_reason) == expected
    repeated = (await api.post(url, headers=bearer(ME))).json()
    assert repeated["changed"] == [] and repeated["left"] == 3
    history = await activity(api)
    assert len(history) == 2 and not any(entry["can_undo"] for entry in history)


async def test_partial_restore_respects_changed_status_and_newer_same_status_decisions(api, db):
    seeker = await add_seeker(db, ME)
    old, later, busy, untouched = [
        await add_opportunity(db, seeker, f"job{i}") for i in range(4)
    ]
    await decide(api, [old], decision="dismiss", reason="employer")
    result = await decide(api, [old, later, busy, untouched], expected_status="discovered")
    assert result["left"] == 1
    await decide(api, [later], decision="back")
    await decide(api, [later])
    async with db() as session:
        job = await session.get(Opportunity, busy)
        job.status = "preparing"
        await session.commit()
    url = f"{PATH}/{result['undo_id']}/undo"
    after = (await api.post(url, headers=bearer(ME))).json()
    assert after["changed"] == [str(untouched)] and after["left"] == 2
    assert {o.id: o.status for o in await rows(db, Opportunity)} == {
        old: "dismissed", later: "saved", busy: "preparing", untouched: "discovered"
    }
    original = next(row for row in await activity(api) if row["id"] == result["undo_id"])
    assert not original["can_undo"]


async def test_no_receipt_for_unchanged_rows_or_agent_and_expired_receipt_is_inert(api, db):
    seeker = await add_seeker(db, ME)
    one, two = [await add_opportunity(db, seeker, x) for x in ("one", "two")]
    changed = await decide(api, [one], auth=agent_bearer(ME))
    assert changed["undo_id"] is None
    assert (await decide(api, [one]))["undo_id"] is None
    receipt = (await decide(api, [two]))["undo_id"]
    async with db() as session:
        entry = await session.get(ActionLedger, uuid.UUID(receipt))
        entry.created_at = utcnow() - timedelta(days=8)
        await session.commit()
    assert not (await activity(api))[0]["can_undo"]
    assert (await api.post(f"{PATH}/{receipt}/undo", headers=bearer(ME))).status_code == 410
    assert {o.status for o in await rows(db, Opportunity)} == {"saved"}


@pytest.mark.parametrize("accepted", [True, False])
async def test_undo_withdraws_only_untouched_learned_proposals_from_that_action(api, db, accepted):
    seeker = await add_seeker(db, ME)
    ids = [await add_opportunity(db, seeker, f"job{i}") for i in range(3)]
    result = await decide(api, ids, decision="dismiss", reason="low_salary")
    rule, = await rows(db, SeekerRule)
    assert rule.status == "proposed" and rule.kind == "no_pay"
    if accepted:
        async with db() as session:
            active = await session.get(SeekerRule, rule.id)
            active.status = "active"
            await session.commit()
    url = f"{PATH}/{result['undo_id']}/undo"
    assert (await api.post(url, headers=bearer(ME))).status_code == 200
    assert [row.status for row in await rows(db, SeekerRule)] == (["active"] if accepted else [])
