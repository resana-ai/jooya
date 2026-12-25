"""Test doubles for Resana Core: a signing key that stands for Core's, and its platform API."""

import json
import re
import time
from typing import Any, Dict, List, Optional, Tuple

import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

ISSUER = "https://core.test"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)

ALL_SCOPES = " ".join(
    f"jooya.{s}"
    for s in (
        "opportunities:read",
        "opportunities:write",
        "applications:read",
        "applications:write",
        "approvals:read",
        "approvals:write",
        "chat:write",
        "control:write",
        "autonomy:write",
        "settings:read",
        "settings:write",
    )
)


def token(sub: str, scope: str = ALL_SCOPES, *, key: Any = KEY, **claims: Any) -> str:
    now = int(time.time())
    body = {"iss": ISSUER, "aud": "resana", "sub": sub, "scope": scope, "iat": now, "exp": now + 600}
    return jwt.encode({**body, **claims}, key, algorithm="RS256", headers={"kid": "test"})


def bearer(sub: str, scope: str = ALL_SCOPES, **claims: Any) -> Dict[str, str]:
    return {"Authorization": f"Bearer {token(sub, scope, **claims)}"}


async def approve(api: Any, card: Any, user_id: str, **body: Any) -> Any:
    """Reads what would be sent, then says yes to exactly that."""
    path, headers = f"/v1/approvals/{card}", bearer(user_id)
    code = (await api.get(f"{path}/summary", headers=headers)).json()["confirm"]
    body = {"decision": "approved", "confirm": code, **body}
    return await api.post(f"{path}/decision", json=body, headers=headers)


def agent_bearer(sub: str, scope: str = ALL_SCOPES) -> Dict[str, str]:
    """A delegated token (RFC 8693): an agent acting for the person."""
    return bearer(sub, scope, aud="jooya", act={"sub": "agent:manshi", "run_id": "run_1"})


def job(job_id: str, title: str, company: str, skills: List[str], **extra: Any) -> Dict[str, Any]:
    """One item of Core's job search."""
    return {
        "id": job_id,
        "external_id": f"jaryan-{job_id}",
        "product": "jaryan",
        "org_id": f"org_{company}",
        "org_name": company,
        "title": title,
        "city": "تهران",
        "remote_type": "hybrid",
        "salary_min": 600_000_000,
        "salary_max": 900_000_000,
        "skills": skills,
        "description_fa": "",
        "url": f"https://jobs.test/{job_id}",
        **extra,
    }


class FakeCore:
    """Answers like Core's platform API and remembers what it was asked."""

    def __init__(self) -> None:
        self.jobs: List[Dict[str, Any]] = []
        self.refuse: Dict[str, Tuple[int, str]] = {}  # path prefix -> status and code
        self.calls: List[Tuple[str, str, Any]] = []
        self.transcript = ""
        self.answer: Optional[str] = None  # what the model says; None: no model answers
        self.answer_finish: Optional[str] = "stop"
        self.applications: Dict[str, str] = {}

    def called(self, method: str, prefix: str) -> List[Any]:
        return [b for m, p, b in self.calls if m == method and p.startswith(prefix)]

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/oauth/token":
            return httpx.Response(200, json={"access_token": "core-token", "expires_in": 300})
        path = request.url.path.removeprefix("/platform/v1")
        raw = request.content
        is_json = request.headers.get("content-type", "").startswith("application/json")
        body = json.loads(raw) if raw and is_json else raw
        self.calls.append((request.method, path, body))
        for prefix, (status, code) in self.refuse.items():
            if path.startswith(prefix):
                return httpx.Response(status, json={"detail": "refused", "code": f"CORE_{code.upper()}"})
        return self._answer(request, path)

    def _answer(self, request: httpx.Request, path: str) -> httpx.Response:
        if path == "/search/jobs":
            page, size = (int(request.url.params.get(name, 1)) for name in ("page", "per_page"))
            part = self.jobs[(page - 1) * size : page * size]
            return httpx.Response(200, json={"items": part, "total": len(self.jobs)})
        if match := re.fullmatch(r"/jobs/(.+)", path):
            found: Optional[Dict[str, Any]] = next(
                (j for j in self.jobs if j["id"] == match.group(1)), None
            )
            return httpx.Response(200, json=found) if found else httpx.Response(404, json={})
        if path == "/grants":
            return httpx.Response(201, json={"grant_id": "grant_1"})
        if path.startswith("/grants/"):
            return httpx.Response(204)
        if path == "/applications":
            key = request.headers["idempotency-key"]
            self.applications.setdefault(key, f"mapp_{len(self.applications) + 1}")
            return httpx.Response(201, json={"application_id": self.applications[key]})
        if path.startswith("/users/"):
            return httpx.Response(200, json={"id": path.rsplit("/", 1)[-1], "name": "سارا"})
        if path in ("/ai/openai/v1/chat/completions", "/ai/openai/free/v1/chat/completions"):
            if self.answer is None:
                return httpx.Response(503, json={"code": "ai_unavailable"})
            message = {"role": "assistant", "content": self.answer}
            choice = {"message": message, "finish_reason": self.answer_finish}
            return httpx.Response(200, json={"choices": [choice]})
        if path == "/files/direct":
            return httpx.Response(201, json={"file_id": "file_1", "scan": "clean"})
        if path == "/ai/audio/transcriptions":
            return httpx.Response(200, json={"text": self.transcript})
        return httpx.Response(200, json={})


async def add_seeker(db: Any, user_id: str, **values: Any) -> Any:
    """A person who finished onboarding."""
    from jooya_api.models.criteria import HuntCriteria
    from jooya_api.models.seeker import Seeker

    async with db() as session:
        seeker = Seeker(
            **{
                "user_id": user_id,
                "status": "active",
                "autonomy_level": "act_with_approval",
                "daily_cap": 3,
                "intake_state": {"skills": ["Python", "FastAPI"]},
                **values,
            }
        )
        session.add(seeker)
        await session.flush()
        session.add(HuntCriteria(seeker_id=seeker.id, target_roles=["Python Developer"]))
        await session.commit()
        return seeker.id


async def add_opportunity(db: Any, seeker_id: Any, name: str = "digikala", **values: Any) -> Any:
    """An opening Core listed."""
    from jooya_agent.models.opportunity import Opportunity

    async with db() as session:
        opp = Opportunity(
            **{
                "seeker_id": seeker_id,
                "source": "core_search",
                "org_id": f"org_{name}",
                "job_posting_id": f"mjob_{name}",
                "cluster_key": f"clk_{name}",
                "company_name": name,
                "title": "Senior Python Developer",
                "match_score": 90,
                "status": "discovered",
                "raw_posting": {
                    "requirements": ["Python"],
                    "external_id": f"jy_{name}",
                    "product": "jaryan",
                },
                **values,
            }
        )
        session.add(opp)
        await session.commit()
        return opp.id


async def rows(db: Any, model: Any) -> List[Any]:
    from sqlalchemy import select

    async with db() as session:
        return list((await session.execute(select(model))).scalars().all())
