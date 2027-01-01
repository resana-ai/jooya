"""Everything a person can do on Jooya's pages, for their assistant.

One entry per action: the REST route it uses and what it does. The input comes from the route itself, and
the call goes through that route in this process with the caller's own token, so sign-in, scopes, limits and
the activity list are the same code as on the page. An action the person has to take themselves
(``person``) changes nothing: it answers with the page where the button is, filled in as far as possible.

``python -m jooya_api.mcp.actions`` prints ``docs/agent-actions.md``. A test compares it with the routes.
"""

import inspect
import os
from copy import copy
from dataclasses import dataclass, field
from string import Formatter
from typing import (
    Annotated,
    Any,
    Callable,
    Dict,
    Iterable,
    List,
    Literal,
    Optional,
    Set,
    Tuple,
    get_args,
    get_type_hints,
)
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, FastAPI
from fastapi.params import Depends, Path, Query
from fastapi.routing import APIRoute
from jooya_agent.models.opportunity import Opportunity
from jooya_apply.models.approval_card import ApprovalCard
from jooya_apply.models.package import ApplicationPackage
from jooya_apply.models.submission import ApplicationSubmission
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from py_common.core_auth import Principal
from py_common.core_client import CoreError, path_id
from py_common.db.session import session_scope
from py_common.mcp_auth import caller
from py_common.money import PAY, in_words, rials, whole_digits
from py_common.waiting import WORKING, in_time, key_of
from pydantic import BaseModel, BeforeValidator, Field, ValidationError, create_model
from pydantic.fields import FieldInfo
from pydantic_core import to_jsonable_python
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from jooya_api.models.seeker import Seeker
from jooya_api.routes.opportunities import PreparedOpportunityResponse

Kind = Literal["read", "write", "person"]
ROWS = 20  # what one answer lists
LONG = 3000  # letters of one text
Part = Annotated[
    int,
    Field(
        ge=1, le=500, description=f"Long lists come {ROWS} rows at a time: 2 gives rows 21 to 40."
    ),
]
# the names a model sees for the ids in the addresses
NAMES = {
    "opp_id": "opportunity_id",
    "card_id": "approval_id",
    "submission_id": "application_id",
    "run_id": "job_search_id",
}
HIDDEN = {
    "seeker_id",
    "user_id",
    "cluster_key",
    "package_id",
    "job_posting_id",
    "normalized_name",
    "file_id",
    "salary_currency",  # amounts are answered in toman, see ``shown``
    "confirm",  # goes with a yes, and only the person says yes
}


@dataclass(frozen=True)
class Action:
    name: str
    kind: Kind
    route: str  # "METHOD /address"; for ``person`` the route behind the button on the page
    scope: str
    says: str
    page: str
    row_page: str = ""  # the page of one row of a list
    undo: str = ""
    before: str = ""  # a list read first, so that the answer can say what was there
    merge: bool = False  # the route replaces the whole thing; what is not named stays as it was
    omit: Tuple[str, ...] = ()
    look: str = ""  # ``person``: read first, so that a wrong id is noticed
    compare: bool = (
        False  # ``person``: say of each of ``fills`` what it is now and what would change
    )
    also: Tuple[str, ...] = ()  # other routes the same action stands for
    fills: Dict[str, Any] = field(default_factory=dict)  # ``person``: what the page takes over
    new_only: bool = False
    slow: bool = False  # waits for a model, which can take longer than Core waits for a tool
    saved: str = ""  # ``slow``: what is stored already while the model works
    without_ai: str = (
        ""  # ``slow``: read when no model answers, so that the person gets what there is
    )


Toman = Annotated[Optional[int], BeforeValidator(whole_digits)]


class SpokenRule(BaseModel):
    """A rule as an assistant says it: the pay is a number of its own, in toman."""

    kind: str = Field(description="no_pay, pay_below, title_has, text_has, company, city or mode")
    value: str = Field(
        default="", max_length=120, description="Not for pay_below: that needs pay_toman."
    )
    pay_toman: Toman = Field(default=None, description=PAY)


OPENING = "/opportunities/{opportunity_id}"
JOB_SEARCH = "/opportunities/searches/{job_search_id}"
APPROVAL = "/approvals/{approval_id}"
APPLICATION = "/applications/{application_id}"
SEARCHES, RULES = "/settings/searches", "/settings/rules"
O_READ, O_WRITE = "jooya.opportunities:read", "jooya.opportunities:write"
A_READ, A_WRITE = "jooya.applications:read", "jooya.applications:write"
S_READ, S_WRITE = "jooya.settings:read", "jooya.settings:write"
WAITING, CONTROL = "jooya.approvals:read", "jooya.control:write"
LINK = "They do it on the page; this tool gives the link."

ACTIONS: List[Action] = [
    # openings
    Action(
        "get_opportunity",
        "read",
        "GET /v1/opportunities/{opp_id}",
        O_READ,
        "Show one job opening: pay, requirements, and why it fits or does not fit the person.",
        OPENING,
    ),
    Action(
        "get_company_facts",
        "read",
        "GET /v1/opportunities/{opp_id}/surroundings",
        O_READ,
        "Show what Resana knows about the company and the pay for a job, and where to practise the "
        "interview.",
        OPENING,
    ),
    Action(
        "search_jobs_now",
        "write",
        "POST /v1/opportunities/hunt",
        O_WRITE,
        "Find new jobs now. Runs a saved search over Resana's openings and keeps the matches.",
        "/opportunities",
        row_page=OPENING.replace("opportunity_id", "id"),
        undo="undo_job_search with the newest id from list_job_searches",
    ),
    Action(
        "check_job_posting",
        "write",
        "POST /v1/opportunities/evaluate-external",
        O_WRITE,
        "Check a job posting from another site or a channel. Give its address or its text; it says how "
        "well the job fits and keeps it with the openings.",
        "/opportunities",
        omit=("platform", "channel_source", "message_id"),
        undo="dismiss_opportunity",
    ),
    Action(
        "explain_match",
        "write",
        "POST /v1/opportunities/{opp_id}/read",
        O_WRITE,
        "Explain a match with AI. It quotes the posting's own words for and against the job.",
        OPENING,
        undo="Nothing to undo: only the quotes on the page changed",
        slow=True,
        without_ai="/v1/opportunities/{opp_id}",
    ),
    Action(
        "save_opportunity",
        "write",
        "POST /v1/opportunities/{opp_id}/save",
        O_WRITE,
        "Save a job opening for later.",
        OPENING,
        undo="dismiss_opportunity",
        also=("POST /v1/opportunities/several",),
    ),
    Action(
        "dismiss_opportunity",
        "write",
        "POST /v1/opportunities/{opp_id}/dismiss",
        O_WRITE,
        "Dismiss a job opening the person does not want. A reason such as low_salary or not_interested "
        "helps.",
        OPENING,
        undo="save_opportunity",
    ),
    Action(
        "prepare_application",
        "write",
        "POST /v1/opportunities/{opp_id}/prepare",
        A_WRITE,
        "Draft a job application using the opportunity_id. Leaves the letter for the person's review. "
        "Nothing is sent. با شناسهٔ فرصت شغلی، پیش‌نویس درخواست همکاری را برای بررسی کارجو آماده "
        "می‌کند و چیزی نمی‌فرستد.",
        "/approvals",
        undo="the person rejects it, see approve_or_reject_application",
        also=("POST /v1/packages/prepare",),
    ),
    # searches that ran
    Action(
        "list_job_searches",
        "read",
        "GET /v1/opportunities/hunts",
        O_READ,
        "List the job searches that ran, with what each looked at, left out and found.",
        "/opportunities",
        row_page=JOB_SEARCH.replace("job_search_id", "id"),
    ),
    Action(
        "get_job_search",
        "read",
        "GET /v1/opportunities/hunts/{run_id}",
        O_READ,
        "Show one job search that ran: every step and the openings it brought.",
        JOB_SEARCH,
    ),
    Action(
        "list_overnight_openings",
        "read",
        "GET /v1/opportunities/overnight",
        O_READ,
        "Show the jobs the scheduled searches found while the person was away, best first.",
        "/opportunities/overnight",
    ),
    Action(
        "stop_job_search",
        "write",
        "POST /v1/opportunities/hunts/{run_id}/stop",
        O_WRITE,
        "Stop a job search that is still working. What it found stays.",
        JOB_SEARCH,
        undo="search_jobs_now starts a new one",
    ),
    Action(
        "undo_job_search",
        "write",
        "POST /v1/opportunities/hunts/{run_id}/undo",
        O_WRITE,
        "Undo a job search. Hides the openings it brought that the person has not decided on.",
        JOB_SEARCH,
        undo="search_jobs_now finds them again",
    ),
    # applications that wait for a yes
    Action(
        "list_waiting_approvals",
        "read",
        "GET /v1/approvals/pending",
        WAITING,
        "List the applications and follow-ups that wait for the person's approval.",
        "/approvals",
        row_page=APPROVAL.replace("approval_id", "id"),
    ),
    Action(
        "get_waiting_approval",
        "read",
        "GET /v1/approvals/{card_id}/summary",
        WAITING,
        "Show one waiting application: the employer, the whole letter and what is shared.",
        APPROVAL,
    ),
    Action(
        "suggest_letter",
        "write",
        "POST /v1/approvals/{card_id}/draft",
        A_WRITE,
        "Use the approval_id of an application already awaiting review to suggest a replacement "
        "letter with AI. Nothing is saved. Use change_letter to save the new wording.",
        APPROVAL,
        undo="Nothing to undo: nothing was saved",
        slow=True,
        without_ai="/v1/approvals/{card_id}/summary",
    ),
    Action(
        "change_letter",
        "write",
        "PUT /v1/approvals/{card_id}/letter",
        A_WRITE,
        "Change the cover letter of a waiting application: edit, shorten or rewrite it. It may only say "
        "what the person has said about themselves.",
        APPROVAL,
        undo="change_letter with the text in result.before",
    ),
    Action(
        "add_employer_questions",
        "write",
        "POST /v1/approvals/{card_id}/answers",
        A_WRITE,
        "Add the questions of the employer's form to a waiting application and suggest answers. The "
        "person approves each answer on the page.",
        APPROVAL,
        undo="remove_employer_question",
        slow=True,
        saved="The questions are on the page already; only the suggested answers are being prepared.",
    ),
    Action(
        "remove_employer_question",
        "write",
        "DELETE /v1/approvals/{card_id}/answers/{answer_id}",
        A_WRITE,
        "Remove a question of the employer's form from a waiting application.",
        APPROVAL,
        undo="add_employer_questions",
    ),
    Action(
        "approve_or_reject_application",
        "person",
        "POST /v1/approvals/{card_id}/decision",
        WAITING,
        f"Approve, send or reject a waiting application or follow-up. {LINK}",
        APPROVAL,
        look="/v1/approvals/{card_id}/summary",
    ),
    # applications
    Action(
        "get_application",
        "read",
        "GET /v1/submissions/{submission_id}/package",
        A_READ,
        "Show one application: its status, letter, answers, résumé and the employer's next step.",
        APPLICATION,
    ),
    Action(
        "cancel_application",
        "write",
        "POST /v1/submissions/{submission_id}/veto-cancel",
        CONTROL,
        "Cancel an approved application that has not gone out yet, while its cancel window is open.",
        APPLICATION,
        undo="prepare_application writes a new one",
    ),
    Action(
        "write_follow_up",
        "write",
        "POST /v1/submissions/{submission_id}/followup",
        A_WRITE,
        "Write a follow-up message for an application without an answer. It waits for approval, and the "
        "person sends it.",
        APPLICATION,
        undo="the person rejects it, see approve_or_reject_application",
    ),
    Action(
        "mark_application_sent",
        "person",
        "POST /v1/submissions/{submission_id}/mark-sent",
        A_READ,
        f"Record that the person sent an application or a follow-up themselves. {LINK}",
        APPLICATION,
        look="/v1/submissions/{submission_id}/package",
        also=("POST /v1/submissions/{submission_id}/followup/mark-sent",),
    ),
    Action(
        "compare_job_offer",
        "person",
        "POST /v1/submissions/{submission_id}/offer-handover",
        A_READ,
        f"Compare a job offer in Separ. {LINK}",
        APPLICATION,
        look="/v1/submissions/{submission_id}/package",
    ),
    # saved searches and rules
    Action(
        "list_saved_searches",
        "read",
        "GET /v1/searches",
        S_READ,
        "List the saved searches with the roles, cities, pay, days and hour of each.",
        SEARCHES,
    ),
    Action(
        "create_saved_search",
        "write",
        "POST /v1/searches",
        S_WRITE,
        "Create a saved search. It runs on chosen days at an hour in Tehran time.",
        SEARCHES,
        undo="delete_saved_search",
    ),
    Action(
        "update_saved_search",
        "write",
        "PUT /v1/searches/{search_id}",
        S_WRITE,
        "Change a saved search: roles, cities, pay, days, hour or daily limit, or switch it off or on. "
        "What is not named stays as it is.",
        SEARCHES,
        before="/v1/searches",
        merge=True,
        undo="update_saved_search with the values in 'before'",
        also=("PUT /v1/seekers/me/criteria",),
    ),
    Action(
        "delete_saved_search",
        "write",
        "DELETE /v1/searches/{search_id}",
        S_WRITE,
        "Delete a saved search. What it found stays.",
        SEARCHES,
        before="/v1/searches",
        undo="create_saved_search with the values in 'before'",
    ),
    Action(
        "try_saved_search",
        "read",
        "POST /v1/searches/trial",
        S_WRITE,
        "Try a search on last week's jobs before saving it. Nothing is saved.",
        SEARCHES,
    ),
    Action(
        "list_rules",
        "read",
        "GET /v1/rules",
        S_READ,
        "List the rules for jobs Jooya leaves out, and the rules it proposes.",
        RULES,
    ),
    Action(
        "create_rule",
        "write",
        "POST /v1/rules",
        S_WRITE,
        "Create a rule that leaves out jobs: no pay named, pay below an amount, a word in the title or "
        "text, a company, a city or a work mode.",
        RULES,
        undo="delete_rule",
    ),
    Action(
        "update_rule",
        "write",
        "PUT /v1/rules/{rule_id}",
        S_WRITE,
        "Change a rule's value, switch it off or on, or accept a proposed rule.",
        RULES,
        before="/v1/rules",
        undo="update_rule with the values in 'before'",
    ),
    Action(
        "delete_rule",
        "write",
        "DELETE /v1/rules/{rule_id}",
        S_WRITE,
        "Delete a rule or decline a proposed one.",
        RULES,
        before="/v1/rules",
        undo="create_rule with the values in 'before'",
    ),
    Action(
        "try_rule",
        "read",
        "POST /v1/rules/trial",
        S_WRITE,
        "Try a rule on last week's jobs: which ones it would leave out. Nothing is saved.",
        RULES,
    ),
    # the person
    Action(
        "get_my_profile",
        "read",
        "GET /v1/seekers/me",
        S_READ,
        "Show the person's settings: main search, blocked employers and what Jooya may do alone.",
        "/settings",
    ),
    Action(
        "get_my_limits",
        "read",
        "GET /v1/me",
        S_READ,
        "Show how many applications went out today and this month, and the limits.",
        "/settings/permission",
    ),
    Action(
        "set_up_jooya",
        "write",
        "POST /v1/seekers/onboard",
        S_WRITE,
        "Set up Jooya for a new person: job titles, skills, cities and pay they look for, and employers "
        "to block.",
        "/settings",
        omit=("autonomy_level", "daily_cap", "primary_channel"),
        new_only=True,
        undo="everything can be changed under Settings",
    ),
    Action(
        "list_facts",
        "read",
        "GET /v1/seekers/me/facts",
        S_READ,
        "List what the person has said about themselves for letters: skills, experience, projects and "
        "education.",
        "/settings/facts",
    ),
    Action(
        "add_fact",
        "person",
        "POST /v1/seekers/me/facts",
        S_READ,
        f"Add a skill, experience, project or education about the person, for letters. {LINK}",
        "/settings/facts",
        fills={
            "category": Literal["skill", "experience", "education", "project"],
            "content": Annotated[str, Field(min_length=2, max_length=300)],
        },
    ),
    Action(
        "delete_fact",
        "person",
        "DELETE /v1/seekers/me/facts/{fact_id}",
        S_READ,
        f"Delete a skill or experience the person no longer wants in letters. {LINK}",
        "/settings/facts",
    ),
    Action(
        "list_blocked_employers",
        "read",
        "GET /v1/seekers/me/blocked-employers",
        S_READ,
        "List the employers the person has blocked.",
        "/settings/employers",
    ),
    Action(
        "block_employer",
        "write",
        "POST /v1/seekers/me/blocked-employers",
        S_WRITE,
        "Block an employer, such as the current one. Waiting applications to them are cancelled.",
        "/settings/employers",
        omit=("core_company_id",),
        undo="the person removes the block, see unblock_employer",
    ),
    Action(
        "unblock_employer",
        "person",
        "DELETE /v1/seekers/me/blocked-employers/{employer_id}",
        S_READ,
        f"Unblock an employer. {LINK}",
        "/settings/employers",
    ),
    Action(
        "change_permission",
        "person",
        "PUT /v1/seekers/me/autonomy",
        S_READ,
        "Change what Jooya may prepare alone, the daily limit of applications and the follow-up days. Name "
        "only what changes; the rest stays as it is, and the answer says what that is. " + LINK,
        "/settings/permission",
        fills={
            "autonomy_level": Optional[Literal["act_with_approval", "autonomous_within_limits"]],
            "daily_cap": Annotated[Optional[int], Field(ge=1, le=10)],
            "followup_days": Annotated[Optional[int], Field(ge=0, le=30, description="0: never.")],
        },
        look="/v1/seekers/me",
        compare=True,
    ),
    Action(
        "get_my_resume",
        "read",
        "GET /v1/resume",
        S_READ,
        "Show which résumé file Jooya keeps for the person and when it came. The page downloads it.",
        "/settings/facts",
        also=("GET /v1/resume/file", "GET /v1/submissions/{submission_id}/resume"),
    ),
    Action(
        "delete_my_resume",
        "person",
        "DELETE /v1/resume",
        S_READ,
        f"Delete the résumé file Jooya keeps. {LINK}",
        "/settings/facts",
    ),
    # overview
    Action(
        "get_jooya_status",
        "read",
        "GET /v1/emergency/status",
        A_READ,
        "Say whether Jooya is working or paused, and how much waits to be sent or approved.",
        "/today",
    ),
    Action(
        "resume_jooya",
        "person",
        "POST /v1/emergency/resume",
        A_READ,
        f"Resume Jooya after a pause. {LINK}",
        "/today",
        look="/v1/emergency/status",
    ),
    Action(
        "list_next_steps",
        "read",
        "GET /v1/advice",
        A_READ,
        "Say what the person should do next in the job search, and why: the four most pressing. hide_next_step "
        "makes room for the next.",
        "/today",
    ),
    Action(
        "hide_next_step",
        "write",
        "POST /v1/advice/hide",
        S_WRITE,
        "Hide a next step the person does not find useful.",
        "/today",
        undo="not possible; a new reason brings a new step",
    ),
    Action(
        "list_weekly_reports",
        "read",
        "GET /v1/reports/weekly",
        A_READ,
        "Show the weekly reports: searches, applications, answers and interviews of each week.",
        "/reports",
    ),
    Action(
        "list_activity",
        "read",
        "GET /v1/activity",
        A_READ,
        "Show the activity log: what Jooya, an assistant or the person did, and when.",
        "/account",
    ),
    Action(
        "export_my_data",
        "person",
        "GET /v1/me/export",
        S_READ,
        f"Export everything Jooya keeps about the person. {LINK}",
        "/account",
    ),
    Action(
        "delete_my_data",
        "person",
        "DELETE /v1/me",
        S_READ,
        f"Delete everything Jooya keeps about the person, for good. {LINK}",
        "/account",
    ),
]

# Tools with code of their own in ``jooya_api.mcp``: what they do, the page's route and the scope.
WRITTEN: Dict[str, Tuple[Kind, str, str]] = {
    "ask_jooya": ("write", "POST /v1/chat/turns", "jooya.chat:write"),
    "list_jooya_applications": ("read", "GET /v1/submissions", A_READ),
    "list_jooya_opportunities": ("read", "GET /v1/opportunities", O_READ),
    "search_records": ("read", "GET /v1/opportunities", O_READ),
    "pause_jooya": ("write", "POST /v1/emergency/stop", CONTROL),
}
NO_TOOL: Dict[str, str] = {
    "POST /v1/approvals/{card_id}/questions": (
        "The signed-in applicant adds blank questions for manual entry without asking an agent."
    ),
    "POST /v1/opportunities/several/{receipt_id}/undo": (
        "Only the signed-in person can undo a selection they made on the openings page."
    ),
    "POST /v1/submissions/{submission_id}/retry": (
        "Only the signed-in applicant can retry delivery after confirming the reviewed résumé."
    ),
    "POST /v1/searches/read": "The assistant itself turns a sentence into a search.",
    "POST /v1/rules/read": "The assistant itself turns a sentence into a rule.",
    "POST /v1/chat/confirm": "`set_up_jooya` saves the same answers.",
    "POST /v1/chat/voice": "Raw audio. The assistant has its own voice input.",
    "GET /v1/imports/{handoff_id}": "Starts with the person's click in Vitrin and a one-time code.",
    "POST /v1/imports/{handoff_id}/accept": "Starts with the person's click in Vitrin and a one-time code.",
    "POST /v1/approvals/{card_id}/chat-decision": "Core's address for one press of a button in a chat.",
    "GET /v1/offer-handovers/{handover}": "Separ's address for a one-time code.",
    "POST /v1/miniapp/session": "Sign-in.",
    "PUT /v1/seekers/me/letters": "Set once on the page; the profile tool shows it.",
}


def web(path: str) -> str:
    return os.environ.get("JOOYA_WEB_URL", "http://localhost:3340").rstrip("/") + path


NOT_PAY = "The word, company, city or work mode (remote, hybrid, on_site). For pay_below send pay_toman instead."


# --- the input of a tool, from its route -------------------------------------


@dataclass(frozen=True)
class Inputs:
    path: Tuple[str, ...]
    query: Tuple[str, ...]
    body: Tuple[str, ...]
    needed: frozenset[str]  # body fields the route cannot do without
    parameters: List[inspect.Parameter]
    parts: bool  # a long list in the answer comes in parts
    paged: bool  # and the route itself takes ``limit`` and ``offset``


def _info(hint: Any, default: Any = ...) -> FieldInfo:
    return create_model("One", v=(hint, default)).model_fields["v"]


def _parameter(name: str, info: FieldInfo, *, optional: bool = False) -> inspect.Parameter:
    rules = list(info.metadata)
    if info.description:
        rules.append(Field(description=info.description))
    kind: Any = Annotated[(info.annotation, *rules)] if rules else info.annotation
    default: Any = inspect.Parameter.empty
    if optional:
        kind, default = Optional[kind], None
    elif not info.is_required():
        default = info.get_default(call_default_factory=True)
    return inspect.Parameter(name, inspect.Parameter.KEYWORD_ONLY, default=default, annotation=kind)


def _model_in(hint: Any) -> Optional[type[BaseModel]]:
    """The body model behind ``Model``, ``Optional[Model]`` or ``Annotated[Model, Body()]``."""
    if isinstance(hint, type):
        return hint if issubclass(hint, BaseModel) else None
    for part in getattr(hint, "__args__", ()):
        if found := _model_in(part):
            return found
    return None


def endpoints(routers: Iterable[APIRouter]) -> Dict[str, Callable[..., Any]]:
    return {
        f"{method} {route.path}": route.endpoint
        for router in routers
        for route in router.routes
        if isinstance(route, APIRoute)
        for method in route.methods or ()
    }


def answers(routers: Iterable[APIRouter]) -> Dict[str, Any]:
    """What each route answers with."""
    return {
        f"{method} {route.path}": route.response_model
        for router in routers
        for route in router.routes
        if isinstance(route, APIRoute)
        for method in route.methods or ()
    }


def _has_list(model: Any, seen: Optional[Set[Any]] = None) -> bool:
    """Whether an answer of this type can hold a list."""
    seen = set() if seen is None else seen
    if model is Any or getattr(model, "__origin__", model) in (list, dict):
        return True
    if model in seen:
        return False
    seen.add(model)
    fields = getattr(model, "model_fields", {})
    return any(
        _has_list(m, seen) for m in (*get_args(model), *(f.annotation for f in fields.values()))
    )


def inputs_of(action: Action, endpoint: Callable[..., Any], answer: Any) -> Inputs:
    address = action.route.split(" ", 1)[1]
    in_path = tuple(name for _, name, _, _ in Formatter().parse(address) if name)
    hints = get_type_hints(endpoint, include_extras=True)
    query: List[str] = []
    body: List[str] = []
    needed: List[str] = []
    made: List[inspect.Parameter] = []
    toman = _info(Toman, None)
    toman.description = PAY
    parts = action.kind == "read" and _has_list(answer)
    paged = parts and "offset" in inspect.signature(endpoint).parameters
    for name, given in inspect.signature(endpoint).parameters.items():
        hint = hints[name]
        marks = getattr(hint, "__metadata__", ())
        if name in in_path:
            made.append(_parameter(NAMES.get(name, name), _info(hint)))
        elif paged and name in ("limit", "offset"):  # ``part`` stands for both
            continue
        elif action.kind == "person" or any(isinstance(m, Depends) for m in marks):
            continue
        elif model := _model_in(hint):
            for key, info in model.model_fields.items():
                if key in action.omit or key == "salary_currency":
                    continue
                body.append(key)
                if key == "min_salary":
                    made.append(_parameter("min_salary_toman", toman))
                elif key == "rule":
                    made.append(_parameter(key, _info(SpokenRule)))
                else:
                    if key == "value":
                        info = copy(info)
                        info.description = NOT_PAY
                        made.append(_parameter("pay_toman", toman))
                    made.append(_parameter(key, info, optional=action.merge))
                if info.is_required():
                    needed.append(key)
        elif any(isinstance(m, (Query, Path)) for m in marks) or name.endswith("_id"):
            query.append(name)
            default = ... if given.default is inspect.Parameter.empty else given.default
            made.append(_parameter(NAMES.get(name, name), _info(hint, default)))
    for name, kind in action.fills.items():
        plain = kind.__origin__ if hasattr(kind, "__metadata__") else kind  # without ``Annotated``
        optional = type(None) in getattr(plain, "__args__", ())
        made.append(_parameter(name, _info(kind, None if optional else ...)))
    if action.merge:
        clear = _info(
            Annotated[List[str], Field(max_length=10, description="Fields to empty.")], []
        )
        made.append(_parameter("clear", clear))
    if parts:
        made.append(_parameter("part", _info(Part, 1)))
    return Inputs(in_path, tuple(query), tuple(body), frozenset(needed), made, parts, paged)


# --- one call ----------------------------------------------------------------


MONTHLY = {
    "min_salary",
    "salary_floor",
    "salary_max",
    "monthly_gross_irr",
}  # rials in every answer of the API


def _pay_in(row: Dict[str, Any]) -> Dict[str, str]:
    """The fields of one row that hold monthly pay in rials, with the name a model sees."""
    found = {k: k.removesuffix("_irr") for k in MONTHLY & row.keys()}
    if {"low", "high", "role"} <= row.keys():
        found |= {"low": "low", "high": "high"}
    if row.get("kind") == "pay_below":
        found["value"] = "pay"
    if row.get("rule") == "own_pay_below":
        found["query"] = "pay"
    if row.get("rule") == "pay":
        found["limit"] = "pay"
    return found


def in_toman(row: Dict[str, Any]) -> Dict[str, Any]:
    """Rials become toman, as a number to send back and in words to read out."""
    pay = _pay_in(row)
    made: Dict[str, Any] = {}
    for key, value in row.items():
        if key not in pay:
            made[key] = value
        elif str(value or "").isdecimal():
            toman = int(value) // 10
            made |= {f"{pay[key]}_toman": toman, f"{pay[key]}_in_words": in_words(toman)}
    return made


class View:
    """What a model needs of an answer: no internal ids, nothing empty, pay in toman, and one ``part`` of a long
    list or text. ``cuts`` says of each one that was cut which part this is, ``more`` whether there is another."""

    def __init__(self, row_page: str = "", part: int = 1, total: Optional[int] = None) -> None:
        self._row_page, self._part = row_page, part
        self._total = total  # the route itself sent only this part of so many rows
        self.cuts: Dict[str, str] = {}
        self.more = False

    def of(self, value: Any, name: str = "", *, inside: bool = False) -> Any:
        """``inside``: a row of a list that was cut. What it holds is given whole."""
        if isinstance(value, dict):
            value = in_toman(value)
            kept = {
                k: self.of(v, f"{name}.{k}" if name else k, inside=inside)
                for k, v in value.items()
                if k not in HIDDEN and v not in (None, [], {})
            }
            if self._row_page and "id" in value:
                kept["page"] = web(self._row_page.format(id=value["id"]))
            return kept
        if isinstance(value, list):
            if not name and self._total is not None:
                self._say("list", ROWS, len(value), self._total)
                inside = True
            elif len(value) > ROWS and not inside:
                total = len(value)
                value = value[(self._part - 1) * ROWS : self._part * ROWS]
                self._say(name or "list", ROWS, len(value), total)
                inside = True
            return [self.of(v, f"{name}[{n}]", inside=inside) for n, v in enumerate(value)]
        if isinstance(value, str) and len(value) > LONG:
            if inside:
                return f"{value[:LONG]} … ({LONG} of {len(value)} characters; read this one alone for all)"
            text = value[(self._part - 1) * LONG : self._part * LONG]
            self._say(f"{name} (characters)", LONG, len(text), len(value))
            return text
        return value

    def _say(self, name: str, size: int, count: int, total: int) -> None:
        first = (self._part - 1) * size
        if total > size or self._part > 1:
            self.cuts[name] = (
                f"{first + 1}-{first + count} of {total}" if count else f"0 of {total}"
            )
        self.more = self.more or first + count < total and count > 0


def shown(value: Any, row_page: str = "") -> Any:
    return View(row_page).of(value)


def refusal(status: int, said_back: Any) -> ToolError:
    problem = said_back if isinstance(said_back, dict) else {}
    code = str(problem.get("code") or f"http-{status}")
    code = {"http-401": "unauthenticated", "http-403": "forbidden"}.get(code, code)
    said = str(problem.get("detail") or "Jooya refused this.")
    wrong = "; ".join(
        f"{str(e.get('name', '')).removeprefix('body.')}: {e.get('msg', '')}"
        for e in problem.get("invalid_params") or []
    )
    return ToolError(f"{code}: {said}{f' {wrong}.' if wrong else ''}")


def pay_in_rials(
    body: Dict[str, Any], values: Dict[str, Any], before: Optional[Dict[str, Any]], page: str
) -> None:
    """The toman an assistant sent, as the rials the route expects. ``body`` is changed in place."""
    try:
        if (salary := values.get("min_salary_toman")) is not None:
            body["min_salary"] = rials(salary, page)
        said = values.get("rule") or values
        rule = body if "value" in body else {}
        if "rule" in body:
            rule = body["rule"] = {"kind": said["kind"], "value": said["value"]}
        pay, kind = said.get("pay_toman"), rule.get("kind") or (before or {}).get("kind")
        if rule and kind == "pay_below" and pay is not None:
            rule["value"] = str(rials(pay, page))
        elif rule and kind == "pay_below" and rule["value"]:
            raise ValueError(f"pay-missing: nothing changed. Send the pay as pay_toman. {PAY}")
        elif rule and pay is not None and kind:
            raise ValueError(
                "invalid-field: pay_toman belongs to the rule pay_below. Nothing changed."
            )
    except ValueError as exc:
        raise ToolError(str(exc)) from exc


class Runner:
    """Calls the API inside this process, as the person whose token came with the tool call."""

    def __init__(self, app: FastAPI, ctx: Context) -> None:
        request = ctx.request_context.request
        given = request.headers if request is not None else {}
        self._app = app
        self._headers = {k: given[k] for k in ("authorization", "x-resana-org") if given.get(k)}
        self.total: Optional[int] = (
            None  # of the last answer, when the route sent one page of a longer list
        )

    async def __call__(self, method: str, address: str, **sent: Any) -> Any:
        status, answer = await self.ask(method, address, **sent)
        if status >= 400:
            raise refusal(status, answer)
        return answer

    async def ask(
        self, method: str, address: str, *, query: Optional[Dict[str, Any]] = None, body: Any = None
    ) -> Tuple[int, Any]:
        transport = httpx.ASGITransport(app=self._app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://jooya") as http:
            answer = await http.request(
                method, address, params=query, json=body, headers=self._headers, timeout=None
            )
        count = answer.headers.get("x-total-count", "")
        self.total = int(count) if count.isdecimal() else None
        try:
            return answer.status_code, answer.json() if answer.content else None
        except ValueError:
            return answer.status_code, None


STILL = (
    "This is still being worked on. Call the same tool again now with exactly the same input: that waits for "
    "this result and is not counted again. Say nothing about the result until it is there."
)


NO_MODEL = (
    "No model answered, so nothing new was written and nothing changed. The result is what Jooya already has, found by "
    "rules. The same call can be tried again later."
)


def in_address(name: str, value: Any) -> str:
    """One value inside an address. ``../x`` or ``x?y=1`` would reach another route than the one this tool names."""
    try:
        return path_id(name, value)
    except CoreError as exc:
        raise ToolError(
            f"invalid-field: {name} is not an id. Nothing changed. Read the id from a list first."
        ) from exc


async def authorized(ctx: Context, *, action: Action, page: Optional[str] = None) -> Principal:
    """Check the same permission before the first call and before returning a retained result."""
    try:
        return await caller(ctx, action.scope)
    except ToolError as exc:
        if not str(exc).startswith("forbidden"):
            raise
        if page is None:
            raw = (ctx.request_context.params or {}).get("arguments") or {}
            refs = {
                field: in_address(field, raw.get(field))
                for _, field, _, _ in Formatter().parse(action.page)
                if field
            }
            page = web(action.page.format(**refs))
        raise ToolError(
            f"forbidden: the assistant may not do this in Jooya. Nothing changed. "
            f"The person can do it themselves on {page}"
        ) from exc


async def _application_state(
    user_id: str, opportunity_id: str, result: Any
) -> Optional[Dict[str, Any]]:
    """The prepare route can reuse a card. Its opportunity status alone cannot prove delivery."""
    if not isinstance(result, dict) or any(
        result.get(key) for key in ("cut", "truncated", "partial", "error")
    ):
        return None
    try:
        prepared = PreparedOpportunityResponse.model_validate(result)
    except ValidationError:
        return None
    if str(prepared.id) != opportunity_id or prepared.status != "preparing":
        return None
    query = (
        select(
            Opportunity.status.label("opening"),
            ApplicationPackage.status.label("package"),
            ApprovalCard.decision,
            ApprovalCard.decided_at,
            ApprovalCard.decided_by,
            ApplicationSubmission.status,
            ApplicationSubmission.approved_at,
            ApplicationSubmission.submitted_at,
            ApplicationSubmission.external_id,
            ApplicationSubmission.grant_id,
        )
        .select_from(ApprovalCard)
        .join(ApplicationPackage, ApplicationPackage.id == ApprovalCard.package_id)
        .join(ApplicationSubmission, ApplicationSubmission.id == ApprovalCard.submission_id)
        .join(Opportunity, Opportunity.id == ApplicationPackage.opportunity_id)
        .join(Seeker, Seeker.id == Opportunity.seeker_id)
        .where(
            Seeker.user_id == user_id,
            Seeker.id == prepared.seeker_id,
            Opportunity.id == prepared.id,
            ApprovalCard.id == prepared.approval_card_id,
            ApprovalCard.kind == "application",
            ApprovalCard.seeker_id == Seeker.id,
            ApplicationPackage.id == prepared.package_id,
            ApplicationPackage.seeker_id == Seeker.id,
            ApplicationSubmission.package_id == ApplicationPackage.id,
            ApplicationSubmission.seeker_id == Seeker.id,
        )
    )
    try:
        async with session_scope() as session:
            row = (await session.execute(query)).one_or_none()
    except SQLAlchemyError:
        # The route already committed. A failed confirmation must not trigger another write.
        return None
    if row is None:
        return None
    waiting = (
        row.opening == "preparing"
        and row.package == "prepared"
        and row.decision == "pending"
        and row.decided_at is None
        and row.decided_by is None
        and row.status == "draft"
        and row.approved_at is None
        and row.submitted_at is None
        and row.external_id is None
        and row.grant_id is None
    )
    sent = (
        row.package == "approved"
        and row.decision == "approved"
        and row.decided_at is not None
        and row.decided_by == user_id
        and row.status == "submitted"
        and row.approved_at is not None
        and row.submitted_at is not None
    )
    if not (waiting or sent):
        return None
    return {"status": row.status, "approval": row.decision, "sent": sent}


async def run(
    action: Action, inputs: Inputs, app: FastAPI, ctx: Context, given: Dict[str, Any]
) -> Dict[str, Any]:
    values = to_jsonable_python(given)
    ids = {
        name: in_address(NAMES.get(name, name), values[NAMES.get(name, name)])
        for name in inputs.path
    }
    method, template = action.route.split(" ", 1)
    address = template.format(**ids)
    page = web(action.page.format(**{NAMES.get(k, k): v for k, v in ids.items()}))
    person = await authorized(ctx, action=action, page=page)
    call = Runner(app, ctx)

    if action.kind == "person":
        about = await call("GET", action.look.format(**ids)) if action.look else None
        filled = {k: values[k] for k in action.fills if values.get(k) is not None}
        if action.compare and about is not None:
            changes = {k: {"from": about[k], "to": v} for k, v in filled.items() if about[k] != v}
            stays = {k: about[k] for k in action.fills if k not in changes}
            about = {"would_change": changes, "stays_as_it_is": stays}
        about = shown(about)
        return {
            "status": "waits_for_the_person",
            "changed": "Nothing yet. Give the person this page; they press the button there.",
            "page": f"{page}?{urlencode(filled)}" if filled else page,
            **({"about": about} if about else {}),
        }

    if action.new_only and (await call("GET", "/v1/me"))["onboarded"]:
        raise ToolError(
            f"already-set-up: Jooya knows this person. Change the settings: {web('/settings')}"
        )
    before: Optional[Dict[str, Any]] = None
    if action.before:
        rows = await call("GET", action.before)
        before = next((r for r in rows if str(r["id"]) in ids.values()), None)
    body: Optional[Dict[str, Any]] = (
        {k: values.get(k) for k in inputs.body} if inputs.body else None
    )
    if body is not None:
        pay_in_rials(body, values, before, page)
    if action.merge and body is not None:
        if before is None:
            raise ToolError(f"not-found: there is none with this id. See {page}")
        clear = {"min_salary" if k == "min_salary_toman" else k for k in values["clear"]}
        if wrong := clear - (set(inputs.body) - inputs.needed):
            raise ToolError(f"invalid-field: these cannot be emptied: {', '.join(sorted(wrong))}")
        said = {k: v for k, v in body.items() if v is not None}
        body = {
            k: v for k, v in ({k: before.get(k) for k in body} | said).items() if k not in clear
        }
    query = {k: values[NAMES.get(k, k)] for k in inputs.query}
    query = {k: v for k, v in query.items() if v is not None}
    part = values["part"] if inputs.parts else 1
    if inputs.paged:
        query |= {"limit": ROWS, "offset": (part - 1) * ROWS}
    if action.name == "prepare_application":
        status, result = await call.ask(method, address, query=query, body=body)
        if status >= 400:
            raise refusal(status, result)
        view = View()
        visible = view.of(result)
        application = None
        if status == 200 and not view.cuts:
            application = await _application_state(person.sub, ids["opp_id"], result)
        if application is None:
            return {
                "status": "unconfirmed",
                "page": page,
                "message": "Check the application in Jooya before trying again. Its status is unclear.",
            }
        if application["sent"]:
            return {"status": "submitted", "page": page, "application": application}
        return {
            "page": page,
            "done": action.name,
            "undo": action.undo,
            "application": application,
            "result": visible,
        }
    if action.slow:
        status, result = await in_time(
            person.sub,
            key_of(action.name, values, person.org_id),
            lambda: call.ask(method, address, query=query, body=body),
        )
        if status == WORKING:
            saved = {"saved": action.saved} if action.saved else {}
            return {"status": "working", **saved, "seconds": result, "message": STILL, "page": page}
        if status == 503 and action.without_ai:
            status, there = await call.ask("GET", action.without_ai.format(**ids))
            if status < 400:
                return {
                    "status": "without_ai",
                    "message": NO_MODEL,
                    "page": page,
                    "result": shown(there),
                }
            status = 503
        if status >= 400:
            raise refusal(status, result)
    else:
        result = await call(method, address, query=query, body=body)
    answer: Dict[str, Any] = {"page": page}
    if action.kind == "write":
        answer |= {"done": action.name, "undo": action.undo}
        if before:
            answer["before"] = shown(before)
    if result is not None:
        view = View(action.row_page, part, call.total if inputs.paged else None)
        answer["result"] = view.of(result)
        if view.cuts:
            answer["shown"] = view.cuts
        if view.more:
            answer["more"] = (
                f"Call again with part {part + 1}." if inputs.parts else "The rest is on the page."
            )
    return answer


def tools(app: FastAPI, routers: Iterable[APIRouter]) -> List[Callable[..., Any]]:
    """One function per action, with the signature its route asks for."""
    routers = list(routers)
    known, said = endpoints(routers), answers(routers)
    return [
        _tool(action, inputs_of(action, known[action.route], said[action.route]), app)
        for action in ACTIONS
    ]


def _tool(action: Action, inputs: Inputs, app: FastAPI) -> Callable[..., Any]:
    async def tool(ctx: Context, **given: Any) -> Dict[str, Any]:
        return await run(action, inputs, app, ctx, given)

    first = inspect.Parameter("ctx", inspect.Parameter.POSITIONAL_OR_KEYWORD, annotation=Context)
    signature = inspect.Signature([first, *inputs.parameters], return_annotation=Dict[str, Any])
    named: Any = tool
    named.__signature__ = signature
    named.__annotations__ = {
        **{p.name: p.annotation for p in signature.parameters.values()},
        "return": Dict[str, Any],
    }
    named.__name__, named.__doc__ = action.name, action.says
    return tool


# --- the table ---------------------------------------------------------------

EFFECT: Dict[Kind, str] = {
    "read": "reads",
    "write": "changes the person's own data",
    "person": "gives a link; the person presses the button",
}


# What the manifest declares, and Core acts on. Nothing here is ``outward`` or ``critical``: no tool sends
# anything to anybody. A tool that only gives a link changes nothing, so it reads.
CLASSES: Dict[str, str] = {
    **{name: kind for name, (kind, _, _) in WRITTEN.items()},
    **{a.name: "read" if a.kind == "person" else a.kind for a in ACTIONS},
}


def covered() -> set[str]:
    named = {route for a in ACTIONS for route in (a.route, *a.also)}
    return named | {route for _, route, _ in WRITTEN.values()} | set(NO_TOOL)


def document() -> str:
    lines = [
        "# What an assistant can do in Jooya",
        "",
        "Written by `python -m jooya_api.mcp.actions`; do not edit it by hand. A test fails when a route has",
        "neither a tool nor a reason here.",
        "",
        "The signed-in person can grant Resana Copilot three additional permissions. Other assistants cannot",
        "request them. `jooya.applications:write` prepares an application or changes its draft. `jooya.settings:read`",
        "shows the saved criteria and preferences. `jooya.settings:write` can change filters, rules and blocked",
        "employers. To change these permissions, review or revoke the grant in your Resana account.",
        "",
        "Every tool uses the person's own token and the same route as the page. No tool reaches an employer:",
        "sending needs the person's yes on the approval's page, or with the button in their own verified chat.",
        "Tools that only give a link change nothing, so the manifest declares them as `read`. Declared as",
        "`critical`, Core would ask for an approval first, and it has none for people without an organisation.",
        "",
        "| Tool | Effect | Route | Scope |",
        "|---|---|---|---|",
    ]
    lines += [f"| `{n}` | {EFFECT[k]} | `{r}` | `{s}` |" for n, (k, r, s) in WRITTEN.items()]
    for a in ACTIONS:
        routes = ", ".join(f"`{r}`" for r in (a.route, *a.also))
        lines.append(f"| `{a.name}` | {EFFECT[a.kind]} | {routes} | `{a.scope}` |")
    lines += ["", "## Routes without a tool", "", "| Route | Reason |", "|---|---|"]
    lines += [f"| `{route}` | {why} |" for route, why in NO_TOOL.items()]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    print(document(), end="")
