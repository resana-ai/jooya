"""Who may do what: another person's rows look missing, and agents stop where the person must act."""

import uuid

import pytest
from jooya_agent.models.opportunity import Opportunity
from jooya_api.main import app
from jooya_api.models.seeker import Seeker
from jooya_apply.models.approval_card import ApprovalCard
from jooya_apply.models.submission import ApplicationSubmission
from support import add_opportunity, add_seeker, agent_bearer, approve, bearer, rows

ME, OTHER = "usr_me", "usr_other"
# the last one needs a token but no scope: see test_an_offer_opens_in_separ_for_a_quarter_of_an_hour
PUBLIC = {"/livez", "/readyz", "/v1/health", "/v1/miniapp/session", "/v1/offer-handovers/{handover}"}


def routes():
    for path, methods in app.openapi()["paths"].items():
        for method in methods:
            if path not in PUBLIC:
                yield method.upper(), path


@pytest.mark.parametrize(("method", "path"), sorted(routes()))
async def test_every_route_needs_a_token_and_its_scope(api, method, path):
    url = path
    for name in ("opp_id", "card_id", "submission_id", "employer_id", "fact_id", "blocked_id", "run_id", "rule_id", "search_id", "answer_id", "receipt_id"):
        url = url.replace("{" + name + "}", str(uuid.uuid4()))
    url = url.replace("{handoff_id}", "hof_06H5K1TJZDRNS1BNP3C2605GCR")
    assert "{" not in url
    assert (await api.request(method, url)).status_code == 401
    refused = await api.request(method, url, headers=bearer(ME, "openid profile"))
    # one press of a button in a chat has a token of its own: a sign-in of any scope is no such token
    assert refused.status_code == (401 if path.endswith("/chat-decision") else 403)


@pytest.fixture
async def theirs(api, db):
    """OTHER has a card waiting; ME is signed in with every scope."""
    await add_seeker(db, ME)
    opp = await add_opportunity(db, await add_seeker(db, OTHER))
    body = (await api.post(f"/v1/opportunities/{opp}/prepare", headers=bearer(OTHER))).json()
    [submission] = await rows(db, ApplicationSubmission)
    return opp, body["approval_card_id"], submission.id


async def test_another_persons_rows_are_404_like_missing_ones(api, db, core, theirs):
    opp, card, submission = theirs
    decision = {"decision": "approved"}
    for template, own_id, body in (
        ("/v1/opportunities/{}/prepare", opp, None),
        ("/v1/opportunities/{}/save", opp, None),
        ("/v1/opportunities/{}/dismiss", opp, {"reason": "no"}),
        ("/v1/approvals/{}/decision", card, decision),
        ("/v1/submissions/{}/veto-cancel", submission, None),
        ("/v1/submissions/{}/mark-sent", submission, None),
    ):
        answers = []
        for row_id in (own_id, uuid.uuid4()):
            got = await api.post(template.format(row_id), json=body, headers=bearer(ME))
            answers.append((got.status_code, got.json()["type"], got.json()["detail"]))
        assert answers[0] == answers[1]
        assert answers[0][0] == 404, template
    got = await api.get(f"/v1/submissions/{submission}/package", headers=bearer(ME))
    assert got.status_code == 404
    prepare = {"opportunity_id": str(opp)}
    got = await api.post("/v1/packages/prepare", json=prepare, headers=bearer(ME))
    assert got.status_code == 404
    for path in ("/v1/opportunities", "/v1/approvals/pending", "/v1/submissions"):
        assert (await api.get(path, headers=bearer(ME))).json() == []
    assert [s.status for s in await rows(db, ApplicationSubmission)] == ["draft"]
    assert core.called("POST", "/applications") == []


async def test_pending_direct_link_beyond_the_inbox_limit_is_subject_only(api, db, core, theirs):
    _, original, submission = theirs
    [card] = await rows(db, ApprovalCard)
    async with db() as session:
        session.add_all([
            ApprovalCard(
                package_id=card.package_id,
                seeker_id=card.seeker_id,
                submission_id=submission,
                decision="pending",
            )
            for _ in range(500)
        ])
        await session.commit()

    path = "/v1/approvals/pending"
    recent = (await api.get(path, headers=bearer(OTHER))).json()
    assert len(recent) == 500 and all(r["id"] != original for r in recent)
    exact = await api.get(path, headers=bearer(OTHER), params={"card_id": original})
    assert exact.headers["cache-control"] == "private, no-store"
    [found] = exact.json()
    assert found["id"] == original and found["submission_id"] == str(submission)
    assert found["decision"] == "pending" and found["confirm"]
    for who, requested in [(ME, original), (OTHER, str(uuid.uuid4()))]:
        answer = await api.get(path, headers=bearer(who), params={"card_id": requested})
        assert answer.status_code == 200 and answer.json() == []
    assert (await api.get(path, headers=bearer(OTHER), params={"card_id": "invalid"})).status_code == 422
    refused = await api.get(path, headers=bearer(OTHER, "openid profile"), params={"card_id": original})
    assert refused.status_code == 403
    decision = await api.post(
        f"/v1/approvals/{original}/decision", headers=bearer(OTHER), json={"decision": "rejected"}
    )
    assert decision.status_code == 200
    assert (await api.get(path, headers=bearer(OTHER), params={"card_id": original})).json() == []
    assert core.called("POST", "/applications") == []


async def test_blocklist_and_facts_of_others_stay(api, db):
    await add_seeker(db, ME)
    await add_seeker(db, OTHER)
    employer = {"employer_name": "اسنپ", "domains": []}
    row = await api.post("/v1/seekers/me/blocked-employers", json=employer, headers=bearer(OTHER))
    fact = await api.post(
        "/v1/seekers/me/facts",
        json={"category": "skill", "content": "Python"},
        headers=bearer(OTHER),
    )
    assert (row.status_code, fact.status_code) == (201, 201), (row.text, fact.text)
    for path in (f"blocked-employers/{row.json()['id']}", f"facts/{fact.json()['id']}"):
        url = f"/v1/seekers/me/{path}"
        assert (await api.delete(url, headers=bearer(ME))).status_code == 404
        assert (await api.delete(url, headers=bearer(OTHER))).status_code == 204


async def test_an_agent_can_prepare_and_stop_but_not_approve_or_resume(api, db, core, theirs):
    _, card, submission = theirs
    agent = agent_bearer(OTHER)
    approve = await api.post(
        f"/v1/approvals/{card}/decision", json={"decision": "approved"}, headers=agent
    )
    assert approve.status_code == 403
    assert (
        await api.post(f"/v1/submissions/{submission}/mark-sent", headers=agent)
    ).status_code == 403
    level = {"autonomy_level": "autonomous_within_limits"}
    assert (await api.put("/v1/seekers/me/autonomy", json=level, headers=agent)).status_code == 403
    assert (await rows(db, ApprovalCard))[0].decision == "pending"
    assert core.calls == []

    assert (await api.post("/v1/emergency/stop", headers=agent)).status_code == 200
    assert (await api.post("/v1/emergency/resume", headers=agent)).status_code == 403
    said = await api.post("/v1/chat/turns", json={"message": "/resume"}, headers=agent)
    assert said.status_code == 403
    assert {s.user_id: s.status for s in await rows(db, Seeker)} == {ME: "active", OTHER: "paused"}
    assert (await api.post("/v1/emergency/resume", headers=bearer(OTHER))).status_code == 200


async def test_approving_sends_once_and_only_for_the_owner(api, db, core, theirs):
    opp, card, _ = theirs
    sent = await approve(api, card, OTHER)
    assert (sent.status_code, sent.json()["status"]) == (200, "submitted")
    again = await approve(api, card, OTHER)
    assert again.status_code == 409
    assert len(core.called("POST", "/applications")) == 1
    third = await api.post(f"/v1/opportunities/{opp}/prepare", headers=bearer(OTHER))
    assert third.status_code == 409


async def test_a_paused_person_cannot_approve_or_prepare(api, db, core, theirs):
    opp, card, _ = theirs
    await api.post("/v1/emergency/stop", headers=bearer(OTHER))
    late = await approve(api, card, OTHER)
    assert late.status_code == 409  # the stop closed the card
    prepare = await api.post(f"/v1/opportunities/{opp}/prepare", headers=bearer(OTHER))
    assert prepare.status_code == 423
    assert core.called("POST", "/applications") == []


async def test_core_down_is_said_and_the_approval_is_kept(api, db, core, theirs):
    _, card, submission = theirs
    core.refuse["/"] = (503, "")
    hunt = await api.post("/v1/opportunities/hunt", headers=bearer(OTHER))
    assert hunt.status_code == 503
    assert [o.id for o in await rows(db, Opportunity)] == [theirs[0]]
    sent = await approve(api, card, OTHER)
    assert (sent.json()["status"], sent.json()["dispatched"]) == ("queued", False)


async def test_the_cancel_window(api, db, core, theirs):
    _, card, submission = theirs
    assert (await approve(api, card, OTHER, cancel_window_hours=1)).status_code == 422
    held = await approve(api, card, OTHER, cancel_window_hours=2)
    assert held.json()["status"] == "veto_window"
    taken_back = await api.post(f"/v1/submissions/{submission}/veto-cancel", headers=bearer(OTHER))
    assert taken_back.json()["status"] == "cancelled"
    assert core.calls == []
