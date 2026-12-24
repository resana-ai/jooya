"""What other Resana products give Jooya: stages from Core, alerts from Jaryan, facts from Shafaf."""

import json
from pathlib import Path

import httpx
import pytest
import yaml
from jooya_agent.models.hunt_run import HuntRun
from jooya_agent.models.opportunity import Opportunity
from jooya_api.events.consumer import handle
from jooya_api.events.handlers import HANDLERS
from jooya_api.models.action_ledger import ActionLedger
from jooya_api.models.blocked_employer import BlockedEmployer
from jooya_apply.models.submission import ApplicationSubmission
from py_common import siblings as siblings_module
from py_common.siblings import Siblings, get_siblings
from support import add_opportunity, add_seeker, approve, bearer, job, rows

ROOT = Path(__file__).resolve().parents[2]
ME = "usr_me"
JOB = "3d0a4c1e-7a55-4c39-9d6f-0f7c1f1b2a10"


class Products:
    """The network edge: every sibling's public API."""

    def __init__(self):
        self.answers = {}
        self.asked = []

    def __call__(self, request):
        assert "authorization" not in request.headers
        self.asked.append((request.url.host, request.url.path, dict(request.url.params)))
        body = self.answers.get((request.url.host, request.url.path))
        return httpx.Response(200, json=body) if body is not None else httpx.Response(404, json={})


@pytest.fixture
def products(monkeypatch):
    edge = Products()
    monkeypatch.setattr(siblings_module, "_siblings", Siblings(transport=httpx.MockTransport(edge)))
    return edge


@pytest.fixture
def registry(core):
    """Core knows Jaryan, Shafaf and Sohbat."""
    real = core._answer

    def answer(request, path):
        if path.startswith("/products/"):
            name = path.rsplit("/", 1)[-1]
            if name not in ("jaryan", "shafaf", "sohbat", "separ"):
                return httpx.Response(404, json={})
            view = {"public_url": f"https://{name}.test/", "mcp": {"url": f"https://{name}-api.test/mcp/"}}
            return httpx.Response(200, json=view)
        return real(request, path)

    core._answer = answer


def event(type_, data, id_="evt_1"):
    return {"specversion": "1.0", "id": id_, "type": type_, "source": "resana://core", "data": data}


async def sent(api, db):
    opp = await add_opportunity(db, await add_seeker(db, ME))
    card = (await api.post(f"/v1/opportunities/{opp}/prepare", headers=bearer(ME))).json()
    answer = await approve(api, card["approval_card_id"], ME)
    assert answer.status_code == 200, answer.text
    [row] = await rows(db, ApplicationSubmission)
    assert (row.status, row.external_id) == ("submitted", "mapp_1")
    return row


def stage(status, id_="evt_1", application="mapp_1"):
    data = {"application_id": application, "status": status, "product": "kadr"}
    return event("core.application.status_changed", data, id_)


async def test_the_employers_stage_reaches_the_application(api, db, core):
    await sent(api, db)
    assert await handle(stage("interview")) is True
    assert await handle(stage("interview")) is False
    [row] = await rows(db, ApplicationSubmission)
    assert (row.status, row.external_status) == ("submitted", "interview")
    assert [o.status for o in await rows(db, Opportunity)] == ["interview"]
    listed = (await api.get("/v1/activity", headers=bearer(ME))).json()
    line = next(x for x in listed if x["action_type"] == "application_interview")
    assert (line["actor"], line["details"]["source"]) == ("employer", "kadr")
    # the same stage again under a new event id is not a second line
    await handle(stage("interview", "evt_2"))
    lines = [x for x in await rows(db, ActionLedger) if x.action_type == "application_interview"]
    assert len(lines) == 1


async def test_a_stage_of_an_application_made_elsewhere_changes_nothing(api, db, core):
    await sent(api, db)
    assert await handle(stage("offer", application="mapp_other")) is True
    assert await handle(stage("submitted", "evt_2")) is True
    [row] = await rows(db, ApplicationSubmission)
    assert row.external_status is None


def from_core(payload, *, subject="mapp_1", time="2026-12-23T12:00:00Z"):
    return {**payload, "source": "resana/core", "subject": subject, "tenantid": "org_digikala", "time": time}


async def test_stale_employer_step_cannot_replace_later_status_without_a_plan(api, db, core):
    await sent(api, db)
    await handle(from_core(stage("hired")))
    plan = {"kind": "interview", "state": "scheduled", "starts_at": "2026-12-28T09:30:00Z"}
    late = step("interview", plan, "evt_2", "2026-12-23T14:00:00+03:30")
    await handle(from_core(late, time=late["time"]))
    [row] = await rows(db, ApplicationSubmission)
    assert (row.external_status, row.next_step) == ("hired", None)


@pytest.mark.parametrize("changed", [{"subject": "other"}, {"tenantid": "org_other"}, {"source": "not-core"}])
async def test_employer_events_must_match_application_origin_and_tenant(api, db, core, changed):
    row = await sent(api, db)
    await handle({**from_core(stage("interview")), **changed})
    grant = event("core.consent.revoked", {"grant_id": row.grant_id}, "evt_2")
    await handle({**from_core(grant, subject=row.grant_id), **changed})
    [after] = await rows(db, ApplicationSubmission)
    assert (after.external_status, after.followup_status) == (None, None)


@pytest.mark.parametrize("revoke_first", [False, True])
async def test_withdrawal_and_consent_can_arrive_in_either_order(api, db, core, revoke_first):
    row = await sent(api, db)
    me, path = bearer(ME), f"/v1/submissions/{row.id}"
    draft = (await api.post(f"{path}/followup", headers=me)).json()
    if revoke_first:
        assert (await approve(api, draft["id"], ME)).status_code == 200
    plan = {"kind": "interview", "state": "scheduled", "starts_at": "2026-12-28T09:30:00Z"}
    await handle(from_core(step("interview", plan, "evt_1", "2026-12-23T12:00:00Z")))
    withdrawn = event("core.application.withdrawn", {"application_id": row.external_id, "product": "kadr"}, "evt_w")
    revoked = event("core.consent.revoked", {"grant_id": row.grant_id, "product": "jooya"}, "evt_r")
    changes = [from_core(withdrawn), from_core(revoked, subject=row.grant_id)]
    if revoke_first:
        changes.reverse()
    for index, change in enumerate(changes):
        assert await handle(change)
        assert not await handle(change)
        await handle(from_core(stage("offer", f"evt_late{index}"), time="2026-12-24T13:00:00Z"))
        view = (await api.get(f"{path}/package", headers=me)).json()
        sub = view["submission"]
        assert sub["external_status"] == ("consent_revoked" if revoke_first and not index else "withdrawn")
        assert sub["status"] == "submitted" and sub["external_id"] == row.external_id
        assert sub["next_step"] is None and sub["followup_status"] == "rejected"
        assert not view["followup_card_id"] and not view["followup_text"]
        assert not (await api.get("/v1/approvals/pending", headers=me)).json()
        for suffix in ("followup", "followup/mark-sent", "offer-handover"):
            assert (await api.post(f"{path}/{suffix}", headers=me)).status_code == 409
    assert sub["status_reason"] == "consent_revoked"
    ledger = [line.action_type for line in await rows(db, ActionLedger)]
    assert ledger.count("application_withdrawn") == ledger.count("application_consent_revoked") == 1


def jaryan_job(**values):
    return {
        "id": JOB,
        "title": "Python Developer",
        "company": "نوین‌راه پارس",
        "location_city": "تهران",
        "remote_mode": "onsite",
        "salary_min": 700_000_000,
        "salary_max": None,
        "salary_currency": "IRR",
        "skills": ["Python"],
        "published_at": "2026-12-23T08:00:00Z",
        "url": f"https://jaryan.test/jobs/{JOB}",
        "status": "active",
        "description": "",
        "employer": None,
        **values,
    }


ALERT = {"alert_id": "a", "user_id": ME, "job_id": JOB, "mode": "instant"}


async def test_a_jaryan_alert_becomes_an_opening_to_consider(db, core, registry, products):
    await add_seeker(db, ME)
    products.answers["jaryan-api.test", f"/v1/jobs/{JOB}"] = jaryan_job()
    assert await handle(event("jaryan.alert.matched", ALERT)) is True
    [opp] = await rows(db, Opportunity)
    assert (opp.source, opp.org_id, opp.title) == ("jaryan_alert", None, "Python Developer")
    assert opp.raw_posting["match"]["matched"] == ["Python"]
    [line] = await rows(db, ActionLedger)
    assert (line.action_type, line.details["source"]) == ("alert_matched", "jaryan")
    # a second alert for the same job, then the job closes
    await handle(event("jaryan.alert.matched", ALERT, "evt_2"))
    assert len(await rows(db, Opportunity)) == 1
    await handle(event("jaryan.job.closed", {"job_id": JOB}, "evt_3"))
    assert [o.status for o in await rows(db, Opportunity)] == ["closed"]


async def test_an_alert_never_passes_the_persons_rules(db, core, registry, products):
    seeker = await add_seeker(db, ME)
    async with db() as session:
        session.add(BlockedEmployer(seeker_id=seeker, employer_name="نوین‌راه پارس", normalized_name="نوین راه پارس"))
        await session.commit()
    products.answers["jaryan-api.test", f"/v1/jobs/{JOB}"] = jaryan_job()
    assert await handle(event("jaryan.alert.matched", ALERT)) is True
    assert await rows(db, Opportunity) == []


@pytest.mark.parametrize("answer", [None, jaryan_job(status="closed")])
async def test_an_alert_for_a_job_that_is_gone(db, core, registry, products, answer):
    await add_seeker(db, ME)
    if answer:
        products.answers["jaryan-api.test", f"/v1/jobs/{JOB}"] = answer
    assert await handle(event("jaryan.alert.matched", ALERT)) is True
    assert await rows(db, Opportunity) == []


async def test_a_paused_jooya_ignores_alerts(db, core, registry, products):
    await add_seeker(db, ME, status="paused", pause_scope="all")
    assert await handle(event("jaryan.alert.matched", ALERT)) is True
    assert products.asked == []


COMPANY = {
    "id": "cmp_1",
    "name_fa": "نوین‌راه پارس",
    "name_en": "Novinrah Pars",
    "url": "https://shafaf.test/companies/novinrah",
    "ratings": {"overall": 3.9, "review_count_bucket": "10-24"},
    "interview_count_bucket": "0",
    "pay_timeliness": 4.2,
}
PAY = {
    "status": "ok",
    "role": {"title_fa": "توسعه‌دهندهٔ پایتون", "title_en": "Python developer"},
    "p50_range": {"min": 700_000_000, "max": 800_000_000, "currency": "IRR"},
    "n_bucket": "25-49",
    "published_at": "2026-12-01T00:00:00Z",
    "url": "https://shafaf.test/salaries/python-developer",
}


async def test_what_shafaf_knows_about_an_opening(api, db, core, registry, products):
    opp = await add_opportunity(db, await add_seeker(db, ME), company_name="نوین راه پارس")
    other = {**COMPANY, "name_fa": "نوین‌راه البرز", "name_en": None}
    products.answers["shafaf-api.test", "/v1/companies"] = {"items": [other, COMPANY]}
    products.answers["shafaf-api.test", "/v1/salaries"] = PAY
    found = (await api.get(f"/v1/opportunities/{opp}/surroundings", headers=bearer(ME))).json()
    assert found["employer"]["url"] == COMPANY["url"]
    assert (found["employer"]["rating"], found["employer"]["interviews"]) == (3.9, None)
    assert (found["pay"]["low"], found["pay"]["people"]) == (700_000_000, "25-49")
    assert found["practice_url"] == "https://sohbat.test/practice"
    assert ME not in json.dumps(products.asked)


async def test_nothing_is_shown_when_nothing_is_known(api, db, core, registry, products):
    opp = await add_opportunity(db, await add_seeker(db, ME))
    products.answers["shafaf-api.test", "/v1/salaries"] = {"status": "insufficient_data"}
    found = (await api.get(f"/v1/opportunities/{opp}/surroundings", headers=bearer(ME))).json()
    assert (found["employer"], found["pay"]) == (None, None)
    assert found["shafaf_url"] == "https://shafaf.test"


async def test_a_silent_shafaf_is_not_an_empty_one(api, db, core, registry, monkeypatch):
    def down(request):
        raise httpx.ConnectError("down")

    monkeypatch.setattr(siblings_module, "_siblings", Siblings(transport=httpx.MockTransport(down)))
    opp = await add_opportunity(db, await add_seeker(db, ME))
    found = (await api.get(f"/v1/opportunities/{opp}/surroundings", headers=bearer(ME))).json()
    assert (found["shafaf_url"], found["employer"], found["pay"]) == (None, None, None)
    assert found["practice_url"]


async def test_products_that_are_not_registered(api, db, core, products):
    real = core._answer
    gone = httpx.Response(404, json={})
    core._answer = lambda request, path: gone if path.startswith("/products/") else real(request, path)
    opp = await add_opportunity(db, await add_seeker(db, ME))
    found = (await api.get(f"/v1/opportunities/{opp}/surroundings", headers=bearer(ME))).json()
    assert found.pop("separ") is False
    assert set(found.values()) == {None} and products.asked == []
    assert await get_siblings().find("shafaf") is None
    path = f"/v1/opportunities/{opp}/surroundings"
    assert (await api.get(path, headers=bearer("usr_other"))).status_code == 404


async def test_a_search_tells_what_it_did(api, db, core):
    seeker = await add_seeker(db, ME)
    async with db() as session:
        session.add(BlockedEmployer(seeker_id=seeker, employer_name="snapp", normalized_name="snapp"))
        await session.commit()
    core.jobs = [
        job("j1", "Python Developer", "digikala", ["Python"]),
        job("j2", "Python Developer", "snapp", ["Python"]),
        job("j3", "Accountant", "divar", ["Excel"]),
    ]
    await api.post("/v1/opportunities/hunt", headers=bearer(ME))
    [run] = (await api.get("/v1/opportunities/hunts", headers=bearer(ME))).json()
    steps = {(s["kind"], s["rule"]): s for s in run["steps"]}
    assert (steps["asked", None]["query"], steps["asked", None]["count"]) == ("Python Developer", 3)
    assert steps["skipped", "blocked"]["count"] == 1
    assert steps["skipped", "score"]["count"] == 1
    assert steps["kept", None]["count"] == 1
    async with db() as session:
        session.add(HuntRun(seeker_id=seeker, run_type="on_demand"))  # made before steps were kept
        await session.commit()
    listed = (await api.get("/v1/opportunities/hunts", headers=bearer(ME))).json()
    assert [] in [r["steps"] for r in listed]


def test_the_manifest_the_handlers_and_the_contracts_agree():
    events = yaml.safe_load((ROOT / "deploy/resana/product.yaml").read_text())["events"]
    assert set(events["consumes"]) == set(HANDLERS)
    folder = ROOT / "contracts/events"
    assert {p.stem for p in folder.glob("*.json")} == set(events["publishes"])
    assert {p.stem for p in (folder / "consumed").glob("*.json")} <= set(HANDLERS)


HOF = "hof_06H5K1TJZDRNS1BNP3C2605GCR"
PDF = b"%PDF-1.7 synthetic"


@pytest.fixture
def handoff(core):
    """Core with one hand-off of a résumé from Vitrin to this person."""
    from datetime import datetime, timezone

    view = {
        "to_product": "jooya",
        "from_product": "vitrin",
        "user_id": ME,
        "file_id": "file_v",
        "purpose": "resume",
        "file_url": "https://browser.test/platform/v1/files/file_v/content?exp=1&sig=s",
        "expires_at": datetime.now(timezone.utc).isoformat(),
    }
    real = core._answer
    file = {
        "content-type": "application/pdf",
        "content-disposition": "inline; filename*=UTF-8''%D8%B1%D8%B2%D9%88%D9%85%D9%87.pdf",
    }
    core.file, core.handoff = (PDF, file), view

    def answer(request, path):
        if path == f"/handoffs/{HOF}":
            return httpx.Response(200, json=view)
        if path == "/files/file_v/content":
            assert request.url.host == "core.test" and "authorization" not in request.headers
            return httpx.Response(200, content=core.file[0], headers=core.file[1])
        if path == "/files/file_1/url":
            return httpx.Response(200, json={"url": "https://browser.test/f"})
        return real(request, path)

    core._answer = answer
    return view


async def test_a_resume_from_vitrin_is_kept_only_after_a_yes(api, db, core, handoff):
    me = bearer(ME)
    seen = await api.get(f"/v1/imports/{HOF}", headers=me)
    assert seen.json() == {
        "name": "رزومه.pdf",
        "content_type": "application/pdf",
        "size": len(PDF),
        "from_product": "vitrin",
    }
    assert (await api.get("/v1/resume", headers=me)).json() is None
    assert core.called("POST", "/files/direct") == []

    kept = await api.post(f"/v1/imports/{HOF}/accept", headers=me)
    assert (kept.status_code, kept.json()["from_product"]) == (201, "vitrin")
    assert (await api.get("/v1/resume", headers=me)).json()["name"] == "رزومه.pdf"
    assert (await api.get("/v1/resume/file", headers=me)).json()["url"] == "https://browser.test/f"
    # used once
    assert (await api.get(f"/v1/imports/{HOF}", headers=me)).status_code == 404
    assert (await api.post(f"/v1/imports/{HOF}/accept", headers=me)).status_code == 404

    assert (await api.delete("/v1/resume", headers=me)).status_code == 204
    assert core.called("DELETE", "/files/file_1")
    assert (await api.get("/v1/resume", headers=me)).json() is None
    assert (await api.get("/v1/resume/file", headers=me)).status_code == 404
    assert (await api.get(f"/v1/imports/{HOF}", headers=me)).status_code == 404


@pytest.mark.parametrize(
    "change", [{"user_id": "usr_other"}, {"to_product": "vitrin"}, {"purpose": "letter"}]
)
async def test_a_hand_off_for_somebody_or_something_else(api, core, handoff, change):
    handoff.update(change)
    answer = await api.get(f"/v1/imports/{HOF}", headers=bearer(ME))
    assert answer.status_code == 404
    assert "/files/file_v/content" not in [p for _, p, _ in core.calls]


async def test_expired_and_unknown_hand_offs_look_the_same(api, core, handoff):
    path, me = f"/v1/imports/{HOF}", bearer(ME)
    core.refuse["/handoffs/"] = (410, "expired")
    expired = await api.get(path, headers=me)
    core.refuse["/handoffs/"] = (404, "not_found")
    unknown = await api.get(path, headers=me)
    assert expired.status_code == unknown.status_code == 404
    assert expired.json()["title"] == unknown.json()["title"]
    core.refuse["/handoffs/"] = (503, "x")
    down = await api.get(path, headers=me)
    core.refuse["/handoffs/"] = (403, "insufficient_scope")
    not_enabled = await api.get(path, headers=me)
    assert down.status_code == not_enabled.status_code == 503
    assert (down.json()["code"], not_enabled.json()["code"]) == ("core-unavailable", "imports-not-enabled")


async def test_only_a_document_of_a_sensible_size(api, core, handoff):
    path, me = f"/v1/imports/{HOF}", bearer(ME)
    core.file = (b"hello", {"content-type": "text/plain"})
    assert (await api.get(path, headers=me)).status_code == 415
    core.file = (b"0" * (10 * 1024 * 1024 + 1), {"content-type": "application/pdf"})
    assert (await api.get(path, headers=me)).status_code == 413


async def test_erasing_a_person_takes_the_resume_too(api, db, core, handoff):
    from jooya_api.models.resume import Resume

    await api.post(f"/v1/imports/{HOF}/accept", headers=bearer(ME))
    await handle(event("core.user.deleted", {"user_id": ME}))
    assert await rows(db, Resume) == []
    assert core.called("DELETE", "/files/file_1")


async def test_mark_sent_replay_cannot_attach_a_later_resume(api, db, core, handoff):
    me = bearer(ME)
    opp = await add_opportunity(db, await add_seeker(db, ME), source="external_forwarded")
    card = (await api.post(f"/v1/opportunities/{opp}/prepare", headers=me)).json()
    submission = (await approve(api, card["approval_card_id"], ME)).json()["submission_id"]
    path = f"/v1/submissions/{submission}"
    first = await api.post(f"{path}/mark-sent", json={"with_resume": False}, headers=me)
    assert first.json()["status"] == "submitted"
    assert (await api.post(f"/v1/imports/{HOF}/accept", headers=me)).status_code == 201
    history = len(await rows(db, ActionLedger))
    for selection in (False, True):
        repeat = await api.post(f"{path}/mark-sent", json={"with_resume": selection}, headers=me)
        assert repeat.status_code == 200
        assert repeat.json()["submitted_at"] == first.json()["submitted_at"]
        assert (await api.get(f"{path}/package", headers=me)).json()["resume"] is None
    assert len(await rows(db, ActionLedger)) == history
    assert not core.called("POST", "/applications") and not core.called("POST", "/grants")


async def test_a_version_that_was_sent_stays_with_its_application(api, db, core, handoff):
    from jooya_api.models.resume import Resume

    me = bearer(ME)
    await api.post(f"/v1/imports/{HOF}/accept", headers=me)
    opp = await add_opportunity(db, await add_seeker(db, ME), source="external_forwarded")
    card = (await api.post(f"/v1/opportunities/{opp}/prepare", headers=me)).json()
    submission = (await approve(api, card["approval_card_id"], ME)).json()["submission_id"]
    path = f"/v1/submissions/{submission}"
    assert (await api.get(f"{path}/resume", headers=me)).status_code == 404
    marked = await api.post(f"{path}/mark-sent", json={"with_resume": True}, headers=me)
    assert marked.json()["status"] == "submitted"
    kept = (await api.get(f"{path}/package", headers=me)).json()["resume"]
    assert (kept["name"], kept["from_product"], kept["available"]) == ("رزومه.pdf", "vitrin", True)

    newer = "hof_06H5K1TJZDRNS1BNP3C2605GCS"
    real = core._answer
    core._answer = lambda request, path: real(request, path.replace(newer, HOF))
    assert (await api.post(f"/v1/imports/{newer}/accept", headers=me)).status_code == 201
    assert core.called("DELETE", "/files/file_1") == []  # the sent one is not deleted
    assert sorted(r.current for r in await rows(db, Resume)) == [False, True]
    assert (await api.get(f"{path}/resume", headers=me)).json()["url"] == "https://browser.test/f"
    await add_seeker(db, "usr_other")
    assert (await api.get(f"{path}/resume", headers=bearer("usr_other"))).status_code == 404


# --- the employer's next step, and an offer on its way to Separ ----------------


def step(status, step_, id_, time_):
    data = {"application_id": "mapp_1", "status": status, "product": "kadr", "step": step_}
    return {**event("core.application.status_changed", data, id_), "time": time_}


async def test_the_next_step_reaches_the_person_with_its_date(api, db, core):
    row = await sent(api, db)
    first = {"kind": "interview", "state": "scheduled", "starts_at": "2026-12-28T09:30:00+00:00"}
    moved = {**first, "state": "rescheduled", "starts_at": "2026-12-29T09:30:00+00:00"}
    await handle(step("interview", first, "evt_1", "2026-12-23T10:00:00Z"))
    await handle(step("interview", moved, "evt_3", "2026-12-23T12:00:00Z"))
    await handle(step("interview", first, "evt_2", "2026-12-23T10:00:00Z"))  # late
    path = f"/v1/submissions/{row.id}/package"
    view = (await api.get(path, headers=bearer(ME))).json()["submission"]
    assert view["external_status"] == "interview"
    assert (view["next_step"]["state"], view["next_step"]["source"]) == ("rescheduled", "kadr")
    assert view["next_step"]["at"].startswith("2026-12-29T09:30")
    kinds = [x.action_type for x in await rows(db, ActionLedger)]
    assert kinds.count("step_interview_scheduled") == kinds.count("step_interview_rescheduled") == 1


async def test_an_offer_opens_in_separ_for_a_quarter_of_an_hour(api, db, core, registry, products):
    from datetime import timedelta

    from jooya_api.models.offer_handover import OfferHandover
    from py_common.db.session import session_scope, utcnow

    row = await sent(api, db)
    path, me = f"/v1/submissions/{row.id}/offer-handover", bearer(ME)
    assert (await api.post(path, headers=me)).status_code == 409  # no offer yet
    offer = {"kind": "offer", "state": "sent", "respond_by": "2026-12-30T21:00:00+00:00"}
    await handle(step("offer", offer, "evt_1", "2026-12-23T10:00:00Z"))
    link = (await api.post(path, headers=me)).json()
    assert link["url"] == "https://separ.test/offers"
    assert products.asked == []  # nothing goes to Separ by itself
    separ = bearer(ME, "", aud="jooya", act={"sub": "separ-web"})  # Separ's token for this person
    open_ = f"/v1/offer-handovers/{link['handover']}"
    assert (await api.get(open_)).status_code == 401  # the id alone opens nothing
    assert (await api.get(open_, headers=bearer("usr_other"))).status_code == 404
    read = await api.get(open_, headers=separ)
    assert read.headers["cache-control"] == "no-store"
    body = read.json()
    assert (body["product"], body["user_id"]) == ("jooya", ME)
    assert body["offer"]["answer_by"] == "2026-12-31"  # the day in Tehran
    assert body["offer"]["monthly_gross_irr"] is None  # the ad's pay is not the offer's
    async with session_scope() as session:
        kept = (await rows(db, OfferHandover))[0]
        (await session.get(OfferHandover, kept.id)).expires_at = utcnow() - timedelta(seconds=1)
    for wrong in (link["handover"], "00000000-0000-4000-8000-000000000000", "x"):
        assert (await api.get(f"/v1/offer-handovers/{wrong}", headers=separ)).status_code == 404


async def test_no_separ_no_link(api, db, core):
    row = await sent(api, db)
    offer = {"kind": "offer", "state": "sent"}
    await handle(step("offer", offer, "evt_1", "2026-12-23T10:00:00Z"))
    core.refuse["/products/"] = (404, "not_found")
    answer = await api.post(f"/v1/submissions/{row.id}/offer-handover", headers=bearer(ME))
    assert answer.status_code == 503


async def test_receipt_lists_only_its_own_updates_in_event_order(api, db, core):
    row = await sent(api, db)
    await add_seeker(db, "usr_other")
    appointment = {"kind": "interview", "state": "scheduled", "starts_at": "2026-12-28T09:30:00Z"}
    moved = {**appointment, "state": "rescheduled", "starts_at": "2026-12-29T09:30:00Z"}
    latest = step("interview", moved, "evt_b", "2026-12-24T13:30:00+03:30")
    await handle(step("interview", appointment, "evt_a", "2026-12-24T09:00:00Z"))
    await handle(latest)
    await handle(latest)
    await handle(stage("hired", "evt_c", application="other"))
    path = f"/v1/submissions/{row.id}/package"
    denied = await api.get(path, headers=bearer("usr_other"))
    assert denied.status_code == 404
    result = await api.get(path, headers=bearer(ME))
    assert result.status_code == 200
    changes = result.json()["employer_updates"]
    assert [entry["kind"] for entry in changes] == ["step_interview_rescheduled", "step_interview_scheduled"]
    assert changes[0]["at"].startswith("2026-12-24T10:00:00")
    assert all(set(entry) == {"kind", "at"} for entry in changes)
    assert result.json()["submission"]["next_step"]["at"].startswith("2026-12-29T09:30:00")
    assert "no-store" in result.headers["cache-control"]


async def test_publisher_consent_revocation_is_bound_to_the_reviewed_posting(api, db, core):
    row = await sent(api, db)
    [posting] = await rows(db, Opportunity)
    data = {
        "grant_id": row.grant_id,
        "product": posting.raw_posting["product"],
        "resource": posting.job_posting_id,
        "purpose": "application",
    }
    for i, change in enumerate((
        {"product": "other"}, {"purpose": "pazira.onboarding"}, {"resource": "mjob_other"},
        {"resource": None},
    )):
        wrong = event("core.consent.revoked", data | change, f"evt_invalid_{i}")
        await handle(from_core(wrong, subject=row.grant_id))
    [untouched] = await rows(db, ApplicationSubmission)
    assert not untouched.external_status
    actual = from_core(event("core.consent.revoked", data, "evt_valid"), subject=row.grant_id)
    assert await handle(actual)
    assert not await handle(actual)
    [changed] = await rows(db, ApplicationSubmission)
    assert changed.external_status == "consent_revoked"
    assert changed.external_id == row.external_id
    view = (await api.get(f"/v1/submissions/{row.id}/package", headers=bearer(ME))).json()
    assert view["submission"]["status_reason"] == "consent_revoked"



async def test_sent_opening_list_and_detail_follow_the_employers_receipt(api, db, core):
    receipt = await sent(api, db)
    [opening] = await rows(db, Opportunity)
    auth = bearer(ME)
    detail = f"/v1/opportunities/{opening.id}"
    for n, status in enumerate(("interview", "offer", "hired")):
        await handle(from_core(stage(status, f"evt_{n}"), time=f"2026-12-23T12:0{n}:00Z"))
        item = (await api.get(detail, headers=auth)).json()
        assert item["submission_id"] == str(receipt.id)
        assert item["status"] == status
        page = await api.get("/v1/opportunities?status=submitted", headers=auth)
        assert page.headers["x-total-count"] == "1"
        assert [(r["id"], r["status"]) for r in page.json()] == [(str(opening.id), status)]
    hired = await api.get("/v1/opportunities?status=hired", headers=auth)
    assert hired.headers["x-total-count"] == "1"
    older = await api.get("/v1/opportunities?status=interview", headers=auth)
    assert older.json() == []
    # A late interview delivery cannot reopen actions or change the hired label.
    await handle(from_core(stage("interview", "evt_old"), time="2026-12-23T12:00:01Z"))
    assert (await api.get(detail, headers=auth)).json()["status"] == "hired"
    assert (await api.post(detail + "/save", headers=auth)).status_code == 409
    assert (await api.post(detail + "/dismiss", headers=auth, json={})).status_code == 409
