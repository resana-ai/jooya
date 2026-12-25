"""Sign-in: only tokens that Core signed, for Jooya, still valid and with the right scope."""

import time

import jwt
import pytest
from fastapi import Depends, FastAPI
from httpx import ASGITransport, AsyncClient
from py_common.core_auth import CurrentPrincipal, Principal, require_person, require_service
from support import ISSUER, OTHER_KEY, agent_bearer, bearer

SCOPE = "jooya.approvals:write"


@pytest.fixture
async def client():
    app = FastAPI()

    @app.get("/me")
    async def me(person: CurrentPrincipal):
        return {"sub": person.sub, "kind": person.kind, "scopes": sorted(person.scopes)}

    @app.get("/scoped")
    async def scoped(person: Principal = Depends(require_person(SCOPE))):
        return {"sub": person.sub}

    @app.get("/human")
    async def human(person: Principal = Depends(require_person(SCOPE, human_only=True))):
        return {"sub": person.sub}

    @app.get("/service")
    async def service(caller: Principal = Depends(require_service("platform"))):
        return {"sub": caller.sub}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


async def test_auth_valid_token(client):
    response = await client.get("/me", headers=bearer("usr_999", SCOPE))
    assert response.status_code == 200
    assert response.json() == {"sub": "usr_999", "kind": "user", "scopes": [SCOPE]}
    assert (await client.get("/scoped", headers=bearer("usr_999", SCOPE))).status_code == 200


async def test_auth_missing_token(client):
    assert (await client.get("/me")).status_code == 401
    assert (await client.get("/me", headers={"X-User-ID": "usr_999"})).status_code == 401


async def test_auth_missing_scope(client):
    assert (await client.get("/scoped", headers=bearer("usr_999", "read:only"))).status_code == 403


@pytest.mark.parametrize(
    "claims",
    [
        {"key": OTHER_KEY},
        {"exp": int(time.time()) - 5},
        {"aud": "vitrin"},
        {"iss": "https://elsewhere.test"},
    ],
    ids=["forged", "expired", "wrong-audience", "wrong-issuer"],
)
async def test_bad_tokens_are_401(client, claims):
    assert (await client.get("/me", headers=bearer("usr_999", **claims))).status_code == 401


async def test_shared_secret_and_unsigned_tokens_are_401(client):
    now = int(time.time())
    body = {"iss": ISSUER, "aud": "resana", "sub": "usr_999", "iat": now, "exp": now + 60}
    for forged in (
        jwt.encode(body, "jooya-dev-secret-key-1234567890-resana", algorithm="HS256"),
        jwt.encode(body, "", algorithm="none"),
        "test-token",
    ):
        response = await client.get("/me", headers={"Authorization": f"Bearer {forged}"})
        assert response.status_code == 401


async def test_disable_auth_does_nothing(client, monkeypatch):
    monkeypatch.setenv("DISABLE_AUTH", "1")
    assert (await client.get("/me")).status_code == 401


async def test_agents_and_services_are_told_apart(client):
    agent = agent_bearer("usr_999", SCOPE)
    assert (await client.get("/scoped", headers=agent)).status_code == 200
    assert (await client.get("/human", headers=agent)).status_code == 403
    service = bearer("svc", f"{SCOPE} platform", aud="jooya", token_type="service")
    assert (await client.get("/scoped", headers=service)).status_code == 403
    assert (await client.get("/service", headers=service)).status_code == 200
    assert (await client.get("/service", headers=bearer("usr_999", "platform"))).status_code == 403
