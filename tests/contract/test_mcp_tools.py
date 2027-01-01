"""Contract tests for Jooya's MCP server at ``/mcp/`` (T087 [US10]): exactly the manifest's tools, with
the REST API's sign-in, and no way to send, approve or resume (FR-040)."""

import asyncio
import json
from datetime import date, timedelta
from itertools import count
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml
from httpx import ASGITransport, AsyncClient, MockTransport, Response
from jooya_agent.models.hunt_run import HuntRun
from jooya_agent.models.opportunity import Opportunity
from jooya_agent.models.weekly_report import WeeklyReport
from jooya_api import ai
from jooya_api.events.handlers import HANDLERS
from jooya_api.main import ROUTERS, create_app
from jooya_api.mcp import SCOPES, actions
from jooya_api.mcp.actions import ACTIONS, CLASSES, WRITTEN, View, covered, document, endpoints
from jooya_api.models.action_ledger import ActionLedger
from jooya_api.models.blocked_employer import BlockedEmployer
from jooya_api.models.criteria import HuntCriteria
from jooya_api.models.resume import Resume
from jooya_api.models.rule import SeekerRule
from jooya_api.models.seeker import Seeker
from jooya_apply.models.approval_card import ApprovalCard
from jooya_apply.models.fact import UserFact
from jooya_apply.models.package import ApplicationPackage
from jooya_apply.models.submission import ApplicationSubmission
from mcp.server.mcpserver.exceptions import ToolError
from py_common import siblings, waiting
from py_common.db.session import Base, utcnow
from py_common.events.outbox import PUBLISHED
from py_common.rates import RateWindow
from sqlalchemy import select, update
from support import OTHER_KEY, add_opportunity, add_seeker, agent_bearer, approve, bearer, job, rows

ROOT = Path(__file__).parents[2]
CONTRACT = json.loads((ROOT / "specs/001-jooya-mvp/contracts/mcp-tools.json").read_text())
MANIFEST = yaml.safe_load((ROOT / "deploy/resana/product.yaml").read_text())
USER = "usr_mcp_tester_101"
FIRST_PARTY_GRANTS = {
    "jooya.applications:write": 6,
    "jooya.settings:read": 14,
    "jooya.settings:write": 11,
}


@pytest.fixture
async def rpc(db):
    app = create_app()
    ready, done = asyncio.Event(), asyncio.Event()

    async def serve():  # its own task: the session manager must be left by the task that entered it
        async with app.router.lifespan_context(app):
            ready.set()
            await done.wait()

    server = asyncio.create_task(serve())
    await ready.wait()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://localhost:9340") as client:

        async def send(method, params=None, headers=None):
            return await client.post(
                "/mcp/",
                json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}},
                headers={
                    "Accept": "application/json, text/event-stream",
                    "MCP-Protocol-Version": "2025-06-18",
                    **(headers or {}),
                },
            )

        yield send
    done.set()
    await server


@pytest.fixture
def call(rpc):
    async def run(tool, arguments=None, headers=None):
        headers = headers or agent_bearer(USER, SCOPES[tool])
        response = await rpc("tools/call", {"name": tool, "arguments": arguments or {}}, headers)
        assert response.status_code == 200, response.text
        result = response.json()["result"]
        return bool(result.get("isError")), result

    return run


def answer(result):
    return result["structuredContent"]


async def test_initialize(rpc):
    params = {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "t", "version": "1"},
    }
    response = await rpc("initialize", params)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    assert response.json()["result"]["serverInfo"]["name"] == "jooya"


async def test_tools_are_exactly_those_declared(rpc):
    tools = {t["name"]: t for t in (await rpc("tools/list")).json()["result"]["tools"]}
    assert set(tools) == set(MANIFEST["tools"]) == set(SCOPES)
    for name, spec in tools.items():
        assert spec["_meta"]["ai.resana/scope"] == SCOPES[name]
        assert spec["_meta"]["ai.resana/subject-only"] is True
    assert {t["name"] for t in CONTRACT["tools"]} == set(WRITTEN)
    for spec in CONTRACT["tools"]:
        published = tools[spec["name"]]["inputSchema"]["properties"]
        assert set(published) == set(spec["inputSchema"]["properties"])
        assert spec["scope"] == SCOPES[spec["name"]]
        assert spec["authorityClass"] == MANIFEST["tools"][spec["name"]]


def test_new_agent_permissions_are_first_party_only():
    public = json.loads((ROOT / "apps/web/scripts/product.json").read_text(encoding="utf-8"))
    for source in (public, MANIFEST):
        declared = {scope["name"]: scope for scope in source["scopes"]}
        for scope, expected_count in FIRST_PARTY_GRANTS.items():
            assert declared[scope]["agent"] is True
            assert declared[scope]["outside"] is False
            assert sum(value == scope for value in SCOPES.values()) == expected_count
        for name in ("jooya.approvals:write", "jooya.autonomy:write"):
            assert not declared[name].get("agent") and name not in SCOPES.values()


def test_classes_are_those_of_the_manifest():
    assert MANIFEST["tools"] == CLASSES
    public = json.loads((ROOT / "apps/web/scripts/product.json").read_text(encoding="utf-8"))
    assert public["tools"] == CLASSES
    # nothing an assistant calls reaches an employer; the person's own acts only give a link
    assert set(CLASSES.values()) == {"read", "write"}
    assert {a.name for a in ACTIONS if a.kind == "person"} >= {
        "approve_or_reject_application",
        "mark_application_sent",
        "resume_jooya",
        "change_permission",
        "add_fact",
        "delete_my_data",
    }


async def test_no_tool_can_widen_what_jooya_does_alone(rpc):
    """How much Jooya may do alone, the daily cap and the time to cancel are changed by the person on the
    page. If a tool ever takes one of them, it must become ``critical`` first, so that it waits for a yes."""
    alone = {
        "autonomy_level",
        "daily_cap",
        "followup_days",
        "cancel_window_hours",
        "primary_channel",
        "confirm",
    }
    listed = (await rpc("tools/list")).json()["result"]["tools"]
    takes = {t["name"] for t in listed if alone & set(t["inputSchema"].get("properties", {}))}
    assert takes == {"change_permission"}
    [permission] = [a for a in ACTIONS if a.name == "change_permission"]
    assert permission.kind == "person"  # it changes nothing and gives the page


def test_every_route_has_a_tool_or_a_reason():
    assert {route for route in endpoints(ROUTERS) if " /v1/" in route} == covered()


def test_the_written_table_is_current():
    assert (ROOT / "docs/agent-actions.md").read_text(encoding="utf-8") == document()


def test_event_types_are_exactly_those_declared():
    assert set(HANDLERS) == set(MANIFEST["events"]["consumes"])
    assert PUBLISHED == set(MANIFEST["events"]["publishes"])


def example(schema, defs):
    """The least a tool accepts, so that the sign-in and not the input decides."""
    schema = defs[schema["$ref"].rsplit("/", 1)[1]] if "$ref" in schema else schema
    if options := schema.get("anyOf"):
        return example(options[0], defs)
    if "enum" in schema or "const" in schema:
        return schema.get("const") or schema["enum"][0]
    kind = schema.get("type")
    if kind == "object":
        needed = schema.get("required", [])
        return {name: example(schema["properties"][name], defs) for name in needed}
    if kind == "array":
        return [example(schema["items"], defs)] * schema.get("minItems", 0)
    if kind in ("integer", "number"):
        return schema.get("minimum", 0)
    if kind == "boolean":
        return False
    if schema.get("format") == "uuid":
        return "0190b3c4-0000-7000-8000-000000000001"
    return "a" * max(schema.get("minLength", 1), 3)


async def test_every_action_needs_its_scope_and_a_refusal_names_the_page(rpc, call, db):
    await add_seeker(db, USER)
    listed = {
        t["name"]: t["inputSchema"] for t in (await rpc("tools/list")).json()["result"]["tools"]
    }
    for action in ACTIONS:
        schema = listed[action.name]
        arguments = example(schema, schema.get("$defs", {}))
        failed, result = await call(action.name, arguments, {"X-User-ID": USER})
        assert failed and "unauthenticated" in result["content"][0]["text"], action.name
        failed, result = await call(action.name, arguments, agent_bearer(USER, "jooya.chat:write"))
        said = result["content"][0]["text"]
        assert failed and "forbidden" in said and "http://localhost:3340/" in said, (
            action.name,
            said,
        )
        assert "{" not in said, action.name
        keyed = agent_bearer(USER, "jooya.chat:write") | {
            "Idempotency-Key": "denied-" + action.name
        }
        denied, reply = await call(action.name, arguments, keyed)
        assert denied and reply["content"][0]["text"] == said, action.name
    assert [s.status for s in await rows(db, Seeker)] == ["active"]
    assert await rows(db, ApplicationSubmission) == []


async def test_drafting_from_an_opportunity_is_distinct_from_rewording_a_letter(
    rpc, call, db, core
):
    tools = {t["name"]: t for t in (await rpc("tools/list")).json()["result"]["tools"]}
    prepare, rewrite = tools["prepare_application"], tools["suggest_letter"]
    assert prepare["inputSchema"]["required"] == ["opportunity_id"]
    assert "opportunity_id" in prepare["description"]
    assert "draft" in prepare["description"].lower() and "پیش‌نویس" in prepare["description"]
    assert "approval_id" in rewrite["inputSchema"]["required"]
    assert "approval_id" in rewrite["description"]

    opp = await add_opportunity(db, await add_seeker(db, USER))
    failed, result = await call("prepare_application", {"opportunity_id": str(opp)})
    assert not failed, result
    [card] = await rows(db, ApprovalCard)
    [submission] = await rows(db, ApplicationSubmission)
    [package] = await rows(db, ApplicationPackage)
    assert package.opportunity_id == opp and package.cover_letter
    assert card.package_id == submission.package_id == package.id
    assert card.decision == "pending" and submission.status == "draft"
    assert submission.approved_at is None and submission.submitted_at is None
    said = answer(result)
    assert said["done"] == "prepare_application"
    assert said["result"]["id"] == str(opp) and said["result"]["status"] == "preparing"
    assert said["result"]["approval_card_id"] == str(card.id)
    assert "package_id" not in said["result"] and "seeker_id" not in said["result"]
    assert said["application"] == {"status": "draft", "approval": "pending", "sent": False}
    failed, again = await call("prepare_application", {"opportunity_id": str(opp)})
    assert not failed and answer(again) == said
    assert [c.id for c in await rows(db, ApprovalCard)] == [card.id]
    assert [s.id for s in await rows(db, ApplicationSubmission)] == [submission.id]
    assert not core.called("POST", "/applications")


@pytest.mark.parametrize("change", ["partial", "missing_card", "other_package", "wrong_status"])
async def test_prepare_does_not_claim_a_draft_from_an_incomplete_reply(
    call, db, core, monkeypatch, change
):
    opp = await add_opportunity(db, await add_seeker(db, USER))
    ask = actions.Runner.ask

    async def altered(*args, **kwargs):
        status, data = await ask(*args, **kwargs)
        assert status == 200
        if change == "partial":
            status = 206
        elif change == "missing_card":
            del data["approval_card_id"]
        elif change == "other_package":
            data["package_id"] = data["approval_card_id"]
        else:
            data["status"] = "saved"
        return status, data

    monkeypatch.setattr(actions.Runner, "ask", altered)
    failed, result = await call("prepare_application", {"opportunity_id": str(opp)})
    assert not failed, result
    said = answer(result)
    assert said["status"] == "unconfirmed" and said["page"].endswith("/approvals")
    assert {"application", "done", "undo"}.isdisjoint(said)
    assert len(await rows(db, ApplicationSubmission)) == 1
    assert not core.called("POST", "/applications")


@pytest.mark.parametrize("window", [None, 2])
async def test_a_person_can_decide_before_the_prepare_receipt_is_read(
    api, call, core, db, monkeypatch, window
):
    opp = await add_opportunity(db, await add_seeker(db, USER))
    ask = actions.Runner.ask

    async def decided(*args, **kwargs):
        status, data = await ask(*args, **kwargs)
        if status == 200:
            assert data["status"] == "preparing"
            decided = await approve(api, data["approval_card_id"], USER, cancel_window_hours=window)
            assert decided.json()["status"] == ("veto_window" if window else "submitted")
        return status, data

    monkeypatch.setattr(actions.Runner, "ask", decided)
    failed, result = await call("prepare_application", {"opportunity_id": str(opp)})
    assert not failed, result
    said = answer(result)
    assert {"done", "undo"}.isdisjoint(said)
    if window:
        assert said["status"] == "unconfirmed" and "application" not in said
    else:
        assert said["status"] == "submitted"
        assert said["application"] == {"status": "submitted", "approval": "approved", "sent": True}
    failed, refused = await call("prepare_application", {"opportunity_id": str(opp)})
    assert failed and "duplicate-application" in refused["content"][0]["text"]
    assert not refused.get("structuredContent")
    assert len(core.called("POST", "/applications")) == (0 if window else 1)


async def test_a_waiting_application_is_never_decided_by_a_tool(call, db, api, core):
    seeker_id = await add_seeker(db, USER)
    opp = await add_opportunity(db, seeker_id)
    card = (await api.post(f"/v1/opportunities/{opp}/prepare", headers=bearer(USER))).json()
    failed, result = await call(
        "approve_or_reject_application", {"approval_id": card["approval_card_id"]}
    )
    assert not failed, result
    said = answer(result)
    assert said["status"] == "waits_for_the_person"
    assert said["page"].endswith(f"/approvals/{card['approval_card_id']}")
    assert "confirm" not in json.dumps(said["about"])
    [submission] = await rows(db, ApplicationSubmission)
    assert (submission.approved_at, submission.submitted_at, submission.external_id) == (None,) * 3
    assert core.called("POST", "/applications") == []


@pytest.mark.parametrize("tool", sorted(WRITTEN))
async def test_sign_in_and_scope_are_required(call, db, tool):
    await add_seeker(db, USER)
    arguments = {"ask_jooya": {"instruction": "/stop"}, "search_records": {"q": "Python"}}.get(
        tool, {}
    )
    for headers, message in (
        ({"X-User-ID": USER}, "unauthenticated"),
        (bearer(USER, SCOPES[tool], key=OTHER_KEY), "unauthenticated"),
        (bearer(USER, "jooya.settings:read"), "forbidden"),
        (bearer("svc", SCOPES[tool], aud="jooya", token_type="service"), "forbidden"),
    ):
        failed, result = await call(tool, arguments, headers)
        assert failed and message in result["content"][0]["text"]
    assert [s.status for s in await rows(db, Seeker)] == ["active"]


def workspace(user, client="resana-copilot"):
    return bearer(
        user,
        SCOPES["search_records"],
        aud="jooya",
        token_type="exchanged",
        org_id="same",
        azp=client,
        act={"sub": "resana-core", "agent": "resana.search"},
    )


async def test_search_records_is_private_and_reaches_old_matches(call, db):
    mine = await add_seeker(db, USER)
    old = await add_opportunity(
        db,
        mine,
        "old",
        title="كارشناس برنامه‌نويسي ۱۲۳",
        company_name="آبی",
        created_at=utcnow() - timedelta(days=90),
    )
    await add_opportunity(db, mine, "second", title="Python", company_name="آبی")
    await add_opportunity(db, await add_seeker(db, "other"), "other", company_name="آبی")
    for headers in (workspace(USER), bearer(USER)):
        failed, reply = await call("search_records", {"q": "ابی 123 برنامه نویسی"}, headers)
        assert not failed
        [found] = answer(reply)["items"]
        assert found["id"] == str(old) and found["url"].endswith(f"/opportunities/{old}")
        assert set(found) == {"id", "title", "kind", "note", "url"}
        _, reply = await call("search_records", {"q": "آبی", "limit": 1}, headers)
        assert answer(reply)["total"] == 2 and len(answer(reply)["items"]) == 1
        args = {"q": "آبی", "limit": 1, "cursor": answer(reply)["next_cursor"]}
        _, reply = await call("search_records", args, headers)
        assert answer(reply)["items"][0]["id"] == str(old)
        assert "next_cursor" not in answer(reply)
        _, reply = await call("search_records", args, workspace("new"))
        assert answer(reply) == {"total": 0, "items": []}
    for q, user in (("۱۲۳", "other"), ("آبی", "new"), ("?!", USER)):
        _, reply = await call("search_records", {"q": q}, workspace(user))
        assert answer(reply) == {"total": 0, "items": []}
    assert (await call("search_records", {"q": "آبی"}, workspace(USER, "outside")))[0]


async def test_list_opportunities_is_the_callers_own_and_pages(call, db):
    mine = await add_seeker(db, USER)
    other = await add_seeker(db, "usr_other")
    for i, name in enumerate(("a", "b", "c")):
        await add_opportunity(
            db, mine, name, match_score=70 + 10 * i, created_at=utcnow() - timedelta(hours=i)
        )
    await add_opportunity(db, mine, "old", created_at=utcnow() - timedelta(days=9))
    await add_opportunity(db, other, "theirs")

    _, result = await call("list_jooya_opportunities", {"limit": 2})
    first = answer(result)
    assert [o["company_name"] for o in first["opportunities"]] == ["a", "b"]
    _, result = await call("list_jooya_opportunities", {"limit": 2, "cursor": first["next_cursor"]})
    assert [o["company_name"] for o in answer(result)["opportunities"]] == ["c"]
    assert answer(result)["next_cursor"] is None
    _, result = await call("list_jooya_opportunities", {"min_score": 80, "status": ["discovered"]})
    assert [o["company_name"] for o in answer(result)["opportunities"]] == ["b", "c"]
    failed, _ = await call("list_jooya_opportunities", {"cursor": "nonsense"})
    assert failed


async def test_pause_really_stops_the_queue(call, db, api):
    seeker_id = await add_seeker(db, USER)
    opp = await add_opportunity(db, seeker_id)
    prepared = await api.post(f"/v1/opportunities/{opp}/prepare", headers=bearer(USER))
    assert prepared.status_code == 200, prepared.text

    until = (utcnow() + timedelta(days=2)).isoformat()
    failed, result = await call(
        "pause_jooya", {"scope": "outward", "until": until, "reason": "travelling"}
    )
    assert not failed, result
    body = answer(result)
    assert body["paused"] is True and body["scope"] == "outward"
    assert (body["cancelled_queue_count"], body["frozen_approvals_count"]) == (1, 1)
    assert [s.status for s in await rows(db, ApplicationSubmission)] == ["cancelled"]
    stop = [r for r in await rows(db, ActionLedger) if r.action_type == "emergency_stop"]
    assert [(r.actor, r.channel) for r in stop] == [("agent", "mcp")]

    _, result = await call("list_jooya_applications", {"status": ["cancelled"]})
    [application] = answer(result)["applications"]
    assert application["status_reason"] == "emergency_stopped"

    failed, _ = await call("pause_jooya", {"until": (utcnow() + timedelta(days=91)).isoformat()})
    assert failed


@pytest.mark.parametrize(
    "words",
    ["send my application to Digikala", "resume Jooya", "همهٔ کارت‌ها را تأیید کن", "/resume"],
)
async def test_ask_jooya_leaves_critical_acts_to_the_person(call, db, core, words):
    await add_seeker(db, USER, status="paused")
    failed, result = await call("ask_jooya", {"instruction": words})
    assert not failed
    assert answer(result)["status"] == "requires_human"
    assert [s.status for s in await rows(db, Seeker)] == ["paused"]
    assert core.calls == []


async def test_ask_jooya_hunts_evaluates_and_stops(call, db, core):
    await add_seeker(db, USER)
    core.jobs = [job("mjob_1", "Python Developer", "دیوار", ["Python", "FastAPI"])]
    _, result = await call("ask_jooya", {"instruction": "find new jobs"})
    assert answer(result)["status"] == "hunted" and answer(result)["new_opportunities"] == 1

    _, result = await call("ask_jooya", {"instruction": "is this good?", "job_ref": "mjob_1"})
    assert answer(result)["status"] == "evaluated"
    assert answer(result)["title"] == "Python Developer"
    failed, _ = await call("ask_jooya", {"instruction": "is this good?", "job_ref": "mjob_404"})
    assert failed
    failed, _ = await call("ask_jooya", {"instruction": "write me a poem"})
    assert failed

    core.refuse["/search/jobs"] = (503, "")
    failed, result = await call("ask_jooya", {"instruction": "find new jobs"})
    assert failed and "core-unavailable" in result["content"][0]["text"]

    _, result = await call("ask_jooya", {"instruction": "/stop"})
    assert answer(result)["status"] == "paused"
    assert [s.status for s in await rows(db, Seeker)] == ["paused"]


@pytest.mark.parametrize(
    ("given", "kept"),
    [
        ("https://jobs.test/9", "https://jobs.test/9"),
        ("javascript:alert(1)", None),
        ("data:text/html,x", None),
        ("jobs.test/9", None),
    ],
)
async def test_only_a_web_address_of_an_opening_is_kept_and_answered(
    api, call, db, core, given, kept
):
    seeker = await add_seeker(db, USER)
    core.jobs = [job("mjob_9", "Python Developer", "دیوار", ["Python"], url=given)]
    await call("ask_jooya", {"instruction": "find new jobs"})
    [found] = await rows(db, Opportunity)
    assert found.job_url == kept and found.raw_posting["url"] == kept
    # one that was stored before addresses were checked is left out of every answer
    old = await add_opportunity(db, seeker, "old", source="url_paste", org_id=None, job_url=given)
    _, listed = await call("list_jooya_opportunities", {})
    assert {o["url"] for o in answer(listed)["opportunities"]} == {kept}
    page = await api.get(f"/v1/opportunities/{old}", headers=bearer(USER))
    assert page.json()["job_url"] == kept
    made = await api.post(f"/v1/opportunities/{old}/prepare", headers=bearer(USER))
    assert made.status_code == 200, made.text
    assert [s.recipient for s in await rows(db, ApplicationSubmission)] == [kept]


SEARCH = {"name": "Backend", "target_roles": ["Python Developer"]}
# a change reads what was there before; Core's token carries every scope the person's client holds
SETTINGS = agent_bearer(USER, "jooya.settings:read jooya.settings:write")


@pytest.mark.parametrize("said", [25_000_000, "۲۵۰۰۰۰۰۰"])
async def test_pay_is_said_in_toman_and_kept_in_rials(call, db, said):
    await add_seeker(db, USER)
    failed, made = await call("create_saved_search", SEARCH | {"min_salary_toman": said})
    assert not failed, made
    result = answer(made)["result"]
    assert (
        result["min_salary_toman"] == 25_000_000
        and "۲۵ میلیون تومان" in result["min_salary_in_words"]
    )
    assert "min_salary" not in result and "salary_currency" not in result
    assert 250_000_000 in [c.min_salary for c in await rows(db, HuntCriteria)]
    # another change leaves the pay as it was, and the pay can be emptied by the name the tool uses
    search = {"search_id": result["id"]}
    _, changed = await call("update_saved_search", search | {"hour": 9}, SETTINGS)
    assert answer(changed)["before"]["min_salary_toman"] == 25_000_000
    assert answer(changed)["result"]["min_salary_toman"] == 25_000_000
    _, emptied = await call(
        "update_saved_search", search | {"clear": ["min_salary_toman"]}, SETTINGS
    )
    assert "min_salary_toman" not in answer(emptied)["result"]


@pytest.mark.parametrize("said", [25, "۳۵", 250_000_000])
async def test_pay_that_cannot_be_right_is_refused_and_nothing_is_saved(call, db, said):
    await add_seeker(db, USER)
    before = len(await rows(db, HuntCriteria))
    for tool, given in (
        ("create_saved_search", SEARCH | {"min_salary_toman": said}),
        ("create_rule", {"kind": "pay_below", "pay_toman": said}),
        ("try_rule", {"rule": {"kind": "pay_below", "pay_toman": said}}),
    ):
        failed, refused = await call(tool, given)
        said_back = refused["content"][0]["text"]
        assert failed and "25000000 for 25 million toman" in said_back and "/settings/" in said_back
    assert len(await rows(db, HuntCriteria)) == before and await rows(db, SeekerRule) == []


async def test_a_rule_about_pay_takes_its_amount_in_toman(call, db):
    await add_seeker(db, USER)
    failed, refused = await call("create_rule", {"kind": "pay_below", "value": "25000000"})
    assert failed and "pay_toman" in refused["content"][0]["text"]
    failed, refused = await call(
        "create_rule", {"kind": "city", "value": "تهران", "pay_toman": 25_000_000}
    )
    assert failed and await rows(db, SeekerRule) == []
    _, made = await call("create_rule", {"kind": "pay_below", "pay_toman": 25_000_000})
    rule = answer(made)["result"]
    assert rule["pay_toman"] == 25_000_000 and "value" not in rule
    assert [r.value for r in await rows(db, SeekerRule)] == ["250000000"]
    _, changed = await call(
        "update_rule", {"rule_id": rule["id"], "pay_toman": 30_000_000}, SETTINGS
    )
    assert answer(changed)["before"]["pay_toman"] == 25_000_000
    assert [r.value for r in await rows(db, SeekerRule)] == ["300000000"]
    failed, _ = await call("create_rule", {"kind": "city", "value": "تهران"})
    assert not failed


async def test_no_tool_names_rials(rpc):
    listed = (await rpc("tools/list", {}, agent_bearer(USER))).json()["result"]["tools"]
    for tool in listed:
        for name, field in tool["inputSchema"].get("properties", {}).items():
            if "salary" in name or "pay" in name:
                assert name.endswith("_toman") and "25000000" in field["description"], tool["name"]
    assert "in rials" not in json.dumps(listed).lower()


LETTER = (
    "با سلام و احترام،\nبرای موقعیت Senior Python Developer در digikala درخواست می‌دهم. "
    "با Python کار می‌کنم و مایلم در تیم شما از آن استفاده کنم.\n\nبا احترام"
)


async def test_every_tool_of_the_manifest_reaches_its_route(call, db, api, core, monkeypatch):
    """Each tool once with real values, so that none points at a route that is not there."""
    nowhere = MockTransport(lambda request: Response(404, json={}))  # the other products
    monkeypatch.setattr(siblings, "_siblings", siblings.Siblings(transport=nowhere))
    used, only_links, keys = set(), set(), count()
    missing_grant = set()
    links = {a.name: a.route for a in ACTIONS if a.kind == "person"}
    delegated = " ".join(scope["name"] for scope in MANIFEST["scopes"] if scope.get("agent"))

    async def snapshot():
        # Include all domain and outbox tables. A retry must not repeat a write
        # or create another delivery, even if the reply itself would be identical.
        async with db() as session:
            return {
                table.name: (
                    await session.execute(select(table).order_by(*table.primary_key.columns))
                ).all()
                for table in Base.metadata.sorted_tables
            }

    async def use(tool, who=USER, **given):
        used.add(tool)
        # as Core sends it: every scope of the person's client, and one key for each call
        headers = workspace(who) if tool == "search_records" else agent_bearer(who, delegated)
        headers["Idempotency-Key"] = f"key-{next(keys)}"
        if SCOPES[tool] in FIRST_PARTY_GRANTS and tool not in missing_grant:
            # Keep every other grant, even the other settings permission. The
            # refusal must not consume the retry key or create any side effect.
            scopes = " ".join(s for s in delegated.split() if s != SCOPES[tool])
            reduced = agent_bearer(who, scopes) | {"Idempotency-Key": headers["Idempotency-Key"]}
            before = await snapshot()
            calls = len(core.calls)
            denied, reply = await call(tool, given, reduced)
            refusal = reply["content"][0]["text"]
            assert denied and "forbidden" in refusal, tool
            assert "http://localhost:3340/" in refusal and "{" not in refusal, tool
            after = await snapshot()
            changed = [name for name, data in before.items() if after[name] != data]
            assert not changed, (tool, changed)
            assert len(core.calls) == calls, tool
            missing_grant.add(tool)
        failed, result = await call(tool, given, headers)
        assert not failed, (tool, result["content"][0]["text"])
        if CLASSES[tool] != "read":
            saved = await snapshot()
            external = len(core.calls)
            assert await call(tool, given, headers) == (failed, result), f"{tool} acted twice"
            narrowed = agent_bearer(who, "openid") | {"Idempotency-Key": headers["Idempotency-Key"]}
            denied, reply = await call(tool, given, narrowed)
            assert denied and "forbidden" in reply["content"][0]["text"], tool
            repeated = await snapshot()
            changed = [name for name, data in saved.items() if repeated[name] != data]
            assert not changed, (tool, changed)
            assert len(core.calls) == external, tool
        said = answer(result)
        if tool in links:
            assert said["status"] == "waits_for_the_person", tool
            only_links.add(tool)
        return said.get("result", said)

    async def press(tool, ids=(), **body):
        """The button on the page the tool gave: the same action by the person."""
        method, address = links[tool].split(" ")
        done = await api.request(
            method, address.format(**dict(ids)), json=body or None, headers=bearer(USER)
        )
        assert done.status_code < 300, (tool, done.status_code, done.text)
        return done.json() if done.content else None

    # a new person, and one who has everything
    await use("set_up_jooya", who="usr_new", target_roles=["Python Developer"], skills=["Python"])
    seeker = await add_seeker(db, USER)
    posting = {
        "posted_at": utcnow().isoformat(),
        "description_fa": "You build APIs in Python.\nThe team is small and kind.",
    }
    core.jobs = [
        job("mjob_1", "Python Developer", "alpha", ["Python"], **posting),
        job("mjob_2", "Python Developer", "beta", ["Python"], **posting),
    ]

    # saved searches, and searches that ran
    search = await use("create_saved_search", **SEARCH, min_salary_toman=25_000_000)
    assert len(await use("list_saved_searches")) == 2
    await use("update_saved_search", search_id=search["id"], hour=9)
    await use("try_saved_search", target_roles=["Python Developer"])
    await use("search_jobs_now", search_id=search["id"])
    [ran] = await use("list_job_searches")
    openings = (await use("get_job_search", job_search_id=ran["id"]))["openings"]
    await use("list_overnight_openings")
    async with db() as session:
        working = HuntRun(seeker_id=seeker, run_type="scheduled_daily", status="working")
        session.add(working)
        await session.commit()
    await use("stop_job_search", job_search_id=str(working.id))
    await use("ask_jooya", instruction="find new jobs")

    # one opening
    first = openings[0]["id"]
    assert (await use("search_records", q="python"))["total"] == len(openings)
    await use("get_opportunity", opportunity_id=first)
    await use("get_company_facts", opportunity_id=first)
    core.answer = json.dumps({"for": [{"quote": "The team is small and kind."}], "against": []})
    await use("explain_match", opportunity_id=first)
    await use("save_opportunity", opportunity_id=first)
    await use("dismiss_opportunity", opportunity_id=first, reason="low_salary")
    await use("undo_job_search", job_search_id=ran["id"])
    await use("delete_saved_search", search_id=search["id"])
    posted = "استخدام برنامه‌نویس پایتون\nشرکت: دیجی‌کالا\nمهارت‌ها: Python, Django\nارسال رزومه به jobs@shop.example"
    await use("check_job_posting", text=posted)
    assert (await use("list_jooya_opportunities"))["opportunities"]

    # facts and an application that waits
    await use("add_fact", category="skill", content="Python")
    fact = await press("add_fact", category="skill", content="Python")
    assert len(await use("list_facts")) == 1
    opp = str(await add_opportunity(db, seeker))
    await use("prepare_application", opportunity_id=opp)
    [waiting] = await use("list_waiting_approvals")
    card = {"approval_id": waiting["id"]}
    [linked] = await use("list_waiting_approvals", **card)
    assert linked["id"] == waiting["id"] and "confirm" not in linked
    await use("get_waiting_approval", **card)
    core.answer = LETTER
    await use("suggest_letter", **card)
    await use("change_letter", **card, text=LETTER)
    core.answer = json.dumps({"1": "I work with Python."})
    [asked] = (
        await use("add_employer_questions", **card, questions=["Which tools?"], language="en")
    )["answers"]
    await use("remove_employer_question", **card, answer_id=asked["id"])
    await use("approve_or_reject_application", **card)
    assert core.called("POST", "/applications") == []
    done = await approve(api, waiting["id"], USER, cancel_window_hours=2)
    assert done.status_code == 200, done.text
    await use("cancel_application", application_id=done.json()["submission_id"])

    # one that was sent
    opp = str(await add_opportunity(db, seeker, "snapp"))
    await use("prepare_application", opportunity_id=opp)
    [waiting] = await use("list_waiting_approvals")
    done = await approve(api, waiting["id"], USER)
    assert done.json()["status"] == "submitted", done.text
    sent = {"application_id": done.json()["submission_id"]}
    await use("get_application", **sent)
    await use("write_follow_up", **sent)
    await use("mark_application_sent", **sent)
    await use("compare_job_offer", **sent)
    assert len((await use("list_jooya_applications"))["applications"]) == 2

    # rules and blocked employers
    rule = await use("create_rule", kind="text_has", value="شیفت شب")
    await use("update_rule", rule_id=rule["id"], value="شب‌کاری")
    await use("try_rule", rule={"kind": "no_pay"})
    assert len(await use("list_rules")) == 1
    await use("delete_rule", rule_id=rule["id"])
    await use("block_employer", employer_name="گاما")
    [blocked] = await use("list_blocked_employers")
    await use("unblock_employer", employer_id=blocked["id"])
    await press("unblock_employer", {"employer_id": blocked["id"]})

    # the person, the overview and the end
    await use("get_my_profile")
    await use("get_my_limits")
    await use("change_permission", daily_cap=2)
    await press("change_permission", autonomy_level="act_with_approval", daily_cap=2)
    async with db() as session:
        session.add(
            Resume(
                user_id=USER,
                handoff_id="hof_1234567890",
                from_product="vitrin",
                name="resume.pdf",
                content_type="application/pdf",
                size=321,
                file_id="file_1",
            )
        )
        await session.commit()
    assert (await use("get_my_resume"))["name"] == "resume.pdf"
    await use("delete_my_resume")
    await press("delete_my_resume")
    assert (await api.get("/v1/resume", headers=bearer(USER))).json() is None
    await use("list_next_steps")
    await use("hide_next_step", key="facts")
    await use("list_weekly_reports")
    await use("list_activity")
    await use("pause_jooya", scope="all")
    await use("get_jooya_status")
    await use("resume_jooya")
    await press("resume_jooya")
    await use("delete_fact", fact_id=fact["id"])
    await press("delete_fact", {"fact_id": fact["id"]})
    await use("export_my_data")
    await press("export_my_data")
    await use("delete_my_data")
    await press("delete_my_data")

    assert used == set(MANIFEST["tools"])
    assert missing_grant == {name for name, scope in SCOPES.items() if scope in FIRST_PARTY_GRANTS}
    assert only_links == set(links)


async def set_status(db, **values):
    async with db() as session:
        await session.execute(update(waiting.ToolCall).values(**values))
        await session.commit()


QUOTED = json.dumps({"for": [{"quote": "You build APIs in Python."}], "against": []})


@pytest.fixture
async def slow(db, core, monkeypatch):
    """A waiting application, and a model that answers only when the test says so."""
    seeker = await add_seeker(db, USER)
    posting = {
        "product": "jaryan",
        "external_id": "jy_1",
        "description": "You build APIs in Python.",
    }
    opp = str(await add_opportunity(db, seeker, raw_posting=posting))
    ready, asked = asyncio.Event(), []

    async def model(route, system, messages, **options):
        asked.append(system)
        await ready.wait()
        return held.says

    monkeypatch.setattr(ai, "chat", model)
    monkeypatch.setattr(waiting, "WAIT_SECONDS", 0.3)
    monkeypatch.setattr(waiting, "LOOK_AGAIN", 0.05)
    held = SimpleNamespace(says=QUOTED, ready=ready, asked=asked, opp=opp, seeker=seeker)
    return held


async def test_a_slow_answer_is_waited_for_with_the_same_words_and_counted_once(call, db, slow):
    given = {"opportunity_id": slow.opp}
    for _ in range(3):
        failed, waits = await call("explain_match", given)
        assert not failed and answer(waits)["status"] == "working"
        assert "exactly the same input" in answer(waits)["message"]
    assert len(slow.asked) == 1
    slow.ready.set()
    for _ in range(2):  # told twice, in case the first answer was lost on its way
        failed, told = await call("explain_match", given)
        assert not failed and answer(told)["done"] == "explain_match"
    assert len(slow.asked) == 1
    assert [w.count for w in await rows(db, RateWindow) if w.work == "ai"] == [1]
    await set_status(db, told_at=utcnow() - timedelta(minutes=2))  # now the person wants a new one
    assert not (await call("explain_match", given))[0]
    assert len(slow.asked) == 2


async def test_a_repeated_key_gets_the_result_and_not_working_again(call, slow):
    key = agent_bearer(USER, SCOPES["explain_match"]) | {"Idempotency-Key": "run-9:call-1"}
    given = {"opportunity_id": slow.opp}
    assert answer((await call("explain_match", given, key))[1])["status"] == "working"
    slow.ready.set()
    assert answer((await call("explain_match", given, key))[1])["done"] == "explain_match"
    assert len(slow.asked) == 1


async def test_two_calls_at_once_do_the_work_once(call, slow):
    slow.ready.set()
    both = await asyncio.gather(
        *(call("explain_match", {"opportunity_id": slow.opp}) for _ in range(2))
    )
    assert [failed for failed, _ in both] == [False, False] and len(slow.asked) == 1


async def test_a_failure_is_told_once_and_can_be_tried_again(call, db, slow):
    slow.says = "no JSON"
    slow.ready.set()
    failed, told = await call("explain_match", {"opportunity_id": slow.opp}, agent_bearer(USER))
    assert (failed, answer(told)["status"], answer(told)["result"]["id"]) == (
        False,
        "without_ai",
        slow.opp,
    )
    assert (await call("explain_match", {"opportunity_id": slow.opp}))[
        0
    ]  # may not read it: a plain refusal
    assert await rows(db, waiting.ToolCall) == []
    slow.says = QUOTED
    assert not (await call("explain_match", {"opportunity_id": slow.opp}))[0]


async def test_an_answer_is_not_told_to_somebody_else_and_goes_with_the_person(call, api, db, slow):
    slow.ready.set()
    given = {"opportunity_id": slow.opp}
    assert not (await call("explain_match", given))[0]
    other = agent_bearer("usr_somebody_else", SCOPES["explain_match"])
    failed, refused = await call("explain_match", given, other)
    assert failed, refused
    assert (await api.delete("/v1/me", headers=bearer(USER))).status_code < 300
    assert await rows(db, waiting.ToolCall) == []


async def test_old_calls_are_removed(call, db, slow):
    slow.ready.set()
    await call("explain_match", {"opportunity_id": slow.opp})
    for age, left in ((0, 1), (2, 0)):
        await set_status(db, started_at=utcnow() - timedelta(days=age))
        async with db() as session:
            await waiting.remove_old(session)
            await session.commit()
        assert len(await rows(db, waiting.ToolCall)) == left


async def test_one_key_makes_one_record(call, db):
    await add_seeker(db, USER)
    before = len(await rows(db, HuntCriteria))
    key = SETTINGS | {"Idempotency-Key": "run-1:call-1"}
    both = await asyncio.gather(*(call("create_saved_search", SEARCH, key) for _ in range(2)))
    again = await call("create_saved_search", SEARCH, key)
    assert not again[0] and both[0] == both[1] == again
    assert len(await rows(db, HuntCriteria)) == before + 1
    # another key or no key is another request, and a refusal is not kept
    assert not (
        await call("create_saved_search", SEARCH, SETTINGS | {"Idempotency-Key": "run-1:call-2"})
    )[0]
    assert not (await call("create_saved_search", SEARCH, SETTINGS))[0]
    assert len(await rows(db, HuntCriteria)) == before + 3
    kept = len(await rows(db, waiting.ToolCall))
    refused = SETTINGS | {"Idempotency-Key": "run-1:call-3"}
    assert (await call("create_rule", {"kind": "pay_below", "pay_toman": 25}, refused))[0]
    assert len(await rows(db, waiting.ToolCall)) == kept


async def test_a_change_of_permission_says_what_changes_and_what_stays(call, db):
    await add_seeker(db, USER, daily_cap=3, followup_days=7)
    _, result = await call("change_permission", {"daily_cap": 2})
    said = answer(result)
    assert said["about"] == {
        "would_change": {"daily_cap": {"from": 3, "to": 2}},
        "stays_as_it_is": {"autonomy_level": "act_with_approval", "followup_days": 7},
    }
    assert said["page"].endswith("/settings/permission?daily_cap=2")  # the page keeps the rest
    [seeker] = await rows(db, Seeker)
    assert (seeker.daily_cap, seeker.followup_days) == (3, 7)


# --- long lists --------------------------------------------------------------


async def add_many(db):
    """45 of everything a person can have many of."""
    mine = await add_seeker(db, USER)
    now = utcnow()
    async with db() as session:
        run = HuntRun(seeker_id=mine, run_type="scheduled_daily", created_at=now)
        session.add(run)
        await session.flush()
        for n in range(45):
            at = now - timedelta(minutes=n)
            opening = Opportunity(
                job_posting_id=f"mjob_{n}",
                seeker_id=mine, source="core_search", cluster_key=f"c{n}", company_name=f"c{n}", title="t",
                match_score=80, status="discovered", hunt_run_id=run.id, created_at=at, raw_posting={},
            )  # fmt: skip
            session.add(opening)
            await session.flush()
            package = ApplicationPackage(
                opportunity_id=opening.id, seeker_id=mine, cover_letter=f"letter {n}"
            )
            session.add(package)
            await session.flush()
            session.add_all(
                [
                    ApplicationSubmission(
                        package_id=package.id, seeker_id=mine, channel="assisted", status="queued"
                    ),
                    ApprovalCard(package_id=package.id, seeker_id=mine),
                    ActionLedger(seeker_id=mine, actor="user", action_type=f"a{n}", created_at=at),
                    HuntRun(
                        seeker_id=mine, run_type="on_demand", created_at=at - timedelta(days=2)
                    ),
                    WeeklyReport(
                        seeker_id=mine,
                        week_end=date(2026, 1, 2) + timedelta(weeks=n),
                        report={"n": n},
                    ),
                    HuntCriteria(seeker_id=mine, name=f"s{n}", target_roles=["x"], is_main=False),
                    SeekerRule(seeker_id=mine, kind="title_has", value=f"r{n}"),
                    BlockedEmployer(seeker_id=mine, employer_name=f"b{n}", normalized_name=f"b{n}"),
                    UserFact(user_id=USER, category="skill", content=f"f{n}", source="person"),
                ]
            )
        await session.commit()


LISTS = {
    "list_activity": 45, "list_job_searches": 46, "list_weekly_reports": 45, "list_saved_searches": 46,
    "list_rules": 45, "list_facts": 45, "list_blocked_employers": 45, "list_waiting_approvals": 45,
}  # fmt: skip


async def test_a_long_list_says_what_it_shows_and_leads_to_the_rest(call, db):
    await add_many(db)
    for tool, total in LISTS.items():
        seen = []
        for part, held in ((1, 20), (2, 20), (3, total - 40)):
            failed, result = await call(tool, {"part": part})
            assert not failed, (tool, result)
            said = answer(result)
            assert len(said["result"]) == held, tool
            first = 20 * (part - 1)
            assert said["shown"] == {"list": f"{first + 1}-{first + held} of {total}"}, tool
            assert ("more" in said) == (part < 3), tool
            seen += [json.dumps(row, sort_keys=True) for row in said["result"]]
        assert len(set(seen)) == total, tool
        _, result = await call(tool, {"part": 9})
        assert answer(result)["shown"] == {"list": f"0 of {total}"} and "more" not in answer(
            result
        ), tool


async def test_a_long_list_inside_an_answer_comes_in_parts_too(call, db):
    await add_many(db)
    _, result = await call("list_overnight_openings", {"part": 3})
    said = answer(result)
    assert (len(said["result"]["openings"]), said["shown"]) == (5, {"openings": "41-45 of 45"})


async def test_pages_with_a_cursor_say_how_many_there_are(call, db):
    await add_many(db)
    for tool, key in (
        ("list_jooya_applications", "applications"),
        ("list_jooya_opportunities", "opportunities"),
    ):
        _, result = await call(tool, {"limit": 20})
        said = answer(result)
        assert (len(said[key]), said["total"], said["shown"]) == (20, 45, "20 of 45"), tool
        _, result = await call(tool, {"limit": 20, "cursor": said["next_cursor"]})
        assert answer(result)["total"] == 45
    assert said["found_after"]  # without ``since`` only the last seven days, and the answer says so


def test_a_long_text_comes_in_parts_and_never_ends_unsaid():
    view = View(part=2)
    assert view.of({"text": "a" * 3000 + "b" * 100}) == {"text": "b" * 100}
    assert view.cuts == {"text (characters)": "3001-3100 of 3100"} and not view.more
    rows_ = View().of([{"text": "a" * 5000} for _ in range(21)])
    assert "3000 of 5000 characters" in rows_[0]["text"]


async def test_words_find_an_opening_in_every_spelling(call, db):
    seeker = await add_seeker(db, USER)
    rare = await add_opportunity(db, seeker, title="كارشناس برنامه‌نويسي", company_name="آبي")
    await add_opportunity(db, seeker, "other")
    for words in ("برنامه نویسی", "ابی", "کارشناس"):
        failed, said = await call("list_jooya_opportunities", {"q": words}, agent_bearer(USER))
        assert not failed
        assert (
            answer(said)["total"],
            [o["opportunity_id"] for o in answer(said)["opportunities"]],
        ) == (1, [str(rare)])


OUTSIDE = [
    "",
    ".",
    "..",
    "../",
    "..%2f",
    "%2e%2e%2f",
    "a/b",
    "a\\b",
    "a?b",
    "a#b",
    "a b",
    "x/../../v1/me",
    "x\n",
]


async def test_no_id_leads_a_tool_to_another_address(call, db, monkeypatch):
    """The value is refused by name, before the caller, a card or any route is asked."""
    reached = []

    async def seen(*given, **_):
        reached.append(given)

    monkeypatch.setattr(actions, "caller", seen)
    monkeypatch.setattr(actions.Runner, "ask", seen)
    known, said = endpoints(ROUTERS), actions.answers(ROUTERS)
    with_ids = [
        (a, i) for a in ACTIONS if (i := actions.inputs_of(a, known[a.route], said[a.route])).path
    ]
    assert len(with_ids) > 15
    for action, inputs in with_ids:
        names = [actions.NAMES.get(name, name) for name in inputs.path]
        for name in names:
            for value in OUTSIDE:
                with pytest.raises(ToolError, match=f"invalid-field: {name} "):
                    await actions.run(
                        action, inputs, None, None, dict.fromkeys(names, "opp_1") | {name: value}
                    )
    assert not reached
    failed, result = await call("get_opportunity", {"opportunity_id": "x/../../me"})
    assert failed and "opportunity_id" in result["content"][0]["text"] and not reached
    assert actions.in_address("id", "job:9b-1_x.2") == "job%3A9b-1_x.2"
