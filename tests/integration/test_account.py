"""The person's own standing, what was done for them, and their data."""

import json

from jooya_api.models.seeker import Seeker
from jooya_apply.models.fact import UserFact
from support import add_opportunity, add_seeker, agent_bearer, bearer, job, rows

ME, OTHER = "usr_account", "usr_neighbour"


async def test_me_before_and_after_onboarding(api, db, core):
    new = (await api.get("/v1/me", headers=bearer(ME))).json()
    assert (new["name"], new["onboarded"], new["status"]) == ("سارا", False, "new")
    opp = await add_opportunity(db, await add_seeker(db, ME))
    await api.post(f"/v1/opportunities/{opp}/prepare", headers=bearer(ME))
    core.refuse["/users"] = (503, "")
    me = (await api.get("/v1/me", headers=bearer(ME))).json()
    assert (me["name"], me["onboarded"], me["status"]) == ("", True, "active")
    assert (me["pending_cards"], me["sent_today"], me["daily_cap"]) == (1, 0, 3)


async def test_export_and_erase(api, db):
    for who in (ME, OTHER):
        opp = await add_opportunity(db, await add_seeker(db, who), name=f"for-{who}")
        prepared = await api.post(f"/v1/opportunities/{opp}/prepare", headers=bearer(who))
        assert prepared.status_code == 200
    archive = (await api.get("/v1/me/export", headers=bearer(ME))).json()
    assert len(archive["application_packages"]) == 1
    assert OTHER not in json.dumps(archive)

    agent = agent_bearer(ME)
    assert (await api.get("/v1/me/export", headers=agent)).status_code == 403
    assert (await api.delete("/v1/me", headers=agent)).status_code == 403
    assert (await api.delete("/v1/me", headers=bearer(ME))).status_code == 204
    assert (await api.get("/v1/me", headers=bearer(ME))).json()["status"] == "new"
    assert (await api.get("/v1/me/export", headers=bearer(ME))).json() == {}
    assert {s.user_id for s in await rows(db, Seeker)} == {OTHER}
    assert {f.user_id for f in await rows(db, UserFact)} == {OTHER}


async def test_hunts_and_activity_can_be_read_back(api, db, core):
    await add_seeker(db, ME)
    core.jobs = [job("mjob_1", "Python Developer", "دیجی‌کالا", ["Python", "Docker"])]
    found = (await api.post("/v1/opportunities/hunt", headers=bearer(ME))).json()
    [opp] = found["opportunities"]
    assert opp["match"] == {"title": True, "matched": ["Python"], "missing": ["Docker"]}
    [run] = (await api.get("/v1/opportunities/hunts", headers=bearer(ME))).json()
    assert (run["postings_evaluated"], run["opportunities_found"]) == (1, 1)

    await api.post(f"/v1/opportunities/{opp['id']}/prepare", headers=bearer(ME))
    [line] = (await api.get("/v1/activity", headers=bearer(ME))).json()
    assert (line["actor"], line["action_type"]) == ("agent", "package_prepared")
    assert line["details"]["company_name"] == "دیجی‌کالا"

    page = (await api.get(f"/v1/opportunities/{opp['id']}", headers=bearer(ME))).json()
    assert page["requirements"] == ["Python", "Docker"]
    assert page["salary_max"] == 900_000_000
    assert page["submission_id"] is None
    [card] = (await api.get("/v1/approvals/pending", headers=bearer(ME))).json()
    assert page["approval_card_id"] == card["id"]
    assert card["shares"] == ["profile.basic", "contact", "resume"]
    assert {"category": "skill", "content": "Python"} in card["facts"]
    await add_seeker(db, OTHER)
    got = await api.get(f"/v1/opportunities/{opp['id']}", headers=bearer(OTHER))
    assert got.status_code == 404


async def test_a_hunt_asks_core_for_the_pay(api, db, core):
    """Core leaves the pay out unless it is asked for."""
    seen = []
    answer = core._answer
    core._answer = lambda request, path: (seen.append(dict(request.url.params)), answer(request, path))[1]
    await add_seeker(db, ME)
    await api.post("/v1/opportunities/hunt", headers=bearer(ME))
    assert seen[-1]["fields"] == "salary,posting"


async def test_a_refusal_carries_its_code(api, db):
    got = (await api.get("/v1/seekers/me", headers=bearer(ME))).json()
    assert got["code"] == "seeker-not-found"
    bad = (await api.put("/v1/seekers/me/criteria", json={}, headers=bearer(ME))).json()
    assert bad["code"] == "validation-error"
    assert bad["invalid_params"][0]["name"] == "body.target_roles"


async def test_me_honors_the_current_workspace_and_never_substitutes_a_stale_hint(api, core, monkeypatch):
    from jooya_api.routes.account import get_core_client

    spaces = [{"id": "org_north", "name": "North"}, {"id": "org_south", "name": "South"}]

    async def profile(_client, person):
        assert person == ME
        return {"id": person, "name": "Dana", "orgs": spaces}

    monkeypatch.setattr(type(get_core_client()), "user", profile)
    for hint, expected in ((None, "org_north"), ("org_south", "org_south"), ("org_removed", None)):
        headers = bearer(ME)
        if hint:
            headers["X-Resana-Org"] = hint
        response = await api.get("/v1/me", headers=headers)
        assert response.status_code == 200
        assert response.json()["org_id"] == expected
        assert response.json()["orgs"] == spaces
