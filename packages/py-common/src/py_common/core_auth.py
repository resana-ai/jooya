"""Sign in with Resana for Jooya: verify Core's access tokens and check scopes.

- RS256/ES256 signatures only, against Core's JWKS, with issuer, audience and expiry required.
- A person's token has the audience ``resana``; a service or delegated token has ``jooya``.
- A delegated token carries an ``act`` claim and is valid only in the organisation it was minted for.
- A press of Approve or Reject in the person's verified chat comes with a token of its own kind
  (``chat_decision``). It names one approval, the version that was shown and the decision, and only
  :func:`chat_press` accepts it; for every other address it is no sign-in at all.
- There is no development bypass: tests sign their own tokens (see ``tests``).
"""

import os
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Annotated, Any

import anyio
import jwt
from fastapi import Depends, Header, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

PRODUCT = "jooya"
CHAT_DECISION = "chat_decision"
CHAT_SECONDS = 300  # the longest such a token may live
bearer = HTTPBearer(auto_error=False, description="Access token from Sign in with Resana")


@dataclass(frozen=True, slots=True)
class Principal:
    sub: str
    scopes: frozenset[str] = frozenset()
    org_id: str | None = None
    name: str | None = None
    email: str | None = None
    kind: str = "user"  # user | service | agent
    agent: str | None = None
    run_id: str | None = None
    client_id: str | None = None
    token: str = field(default="", repr=False)
    assistant: bool = False

    @property
    def is_human(self) -> bool:
        return self.kind == "user"


def issuer() -> str:
    return os.environ.get("CORE_ISSUER", "http://localhost:8080").rstrip("/")


@lru_cache(maxsize=4)
def _jwks(url: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(url, cache_keys=True, lifespan=300, timeout=5)


def signing_key(token: str) -> Any:
    url = os.environ.get("CORE_JWKS_URL") or f"{issuer()}/.well-known/jwks.json"
    return _jwks(url).get_signing_key_from_jwt(token).key


def _unauthenticated(detail: str) -> HTTPException:
    return HTTPException(401, detail, headers={"WWW-Authenticate": "Bearer"})


def _actor(act: Any) -> tuple[str | None, str | None]:
    """The outermost agent of an RFC 8693 chain and the first run id along it."""
    if not isinstance(act, dict) or not act.get("sub"):
        return None, None
    agent = str(act.get("agent") or act["sub"])
    link: Any = act
    while isinstance(link, dict):
        if run := link.get("run") or link.get("run_id"):
            return agent, str(run)[:120]
        link = link.get("act")
    return agent, None


def _is_ours(claims: dict[str, Any]) -> bool:
    """Only a direct exchange by Core's own assistant, never a connected application."""
    clients = os.environ.get("CORE_ASSISTANT_CLIENTS", "resana-copilot")
    trusted = {"resana-core", *(client.strip() for client in clients.split(",") if client.strip())}
    act = claims.get("act")
    return (
        claims.get("token_type") == "exchanged"
        and claims.get("azp") in trusted
        and isinstance(act, dict)
        and act.get("sub") == "resana-core"
        and not act.get("act")
    )


def principal_from_claims(claims: dict[str, Any], token: str = "", org: str | None = None) -> Principal:
    minted_for = claims.get("org_id")
    if claims.get("token_type") == "exchanged" and org is not None and org != minted_for:
        raise HTTPException(403, "Delegation is not valid for this organization")
    scope = claims.get("scope") or ""
    agent, run_id = _actor(claims.get("act"))
    service = claims.get("token_type") == "service" or claims.get("resana_actor") == "service"
    client = claims.get("azp") or claims.get("client_id")
    return Principal(
        sub=str(claims["sub"]),
        scopes=frozenset(scope.split() if isinstance(scope, str) else scope),
        org_id=org or (str(minted_for) if minted_for else None),
        name=claims.get("name"),
        email=claims.get("email"),
        kind="agent" if agent else "service" if service else "user",
        agent=agent,
        run_id=run_id,
        client_id=str(client) if client else None,
        assistant=agent is not None and _is_ours(claims),
        token=token,
    )


async def _claims(token: str, audience: list[str]) -> dict[str, Any]:
    try:
        key = await anyio.to_thread.run_sync(signing_key, token)
        return jwt.decode(
            token,
            key,
            algorithms=["RS256", "ES256"],
            audience=audience,
            issuer=issuer(),
            options={"require": ["exp", "iat", "sub"]},
        )
    except jwt.PyJWKClientConnectionError as exc:
        raise HTTPException(503, "Resana sign-in is unavailable") from exc
    except jwt.PyJWTError as exc:
        raise _unauthenticated("Invalid or expired token") from exc


async def verify(token: str, org: str | None = None) -> Principal:
    claims = await _claims(token, [PRODUCT, "resana"])
    if claims.get("token_type") == CHAT_DECISION:
        raise _unauthenticated("This token decides one approval and nothing else")
    return principal_from_claims(claims, token, org)


@dataclass(frozen=True, slots=True)
class ChatPress:
    """One press of a button that Core showed the person in their own, verified chat."""

    id: str
    sub: str
    approval_id: str
    version: str
    approve: bool
    via: str


async def chat_press(
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> ChatPress:
    if creds is None:
        raise _unauthenticated("Authentication required")
    claims = await _claims(creds.credentials, [PRODUCT])
    named = [claims.get(k) for k in ("jti", "approval_id", "version", "decision", "via")]
    if (
        claims.get("token_type") != CHAT_DECISION
        or claims.get("act")
        or claims["exp"] - claims["iat"] > CHAT_SECONDS
        or not all(isinstance(v, str) and 0 < len(v) <= 100 for v in named)
        or claims["decision"] not in ("approved", "rejected")
        or claims["via"] not in ("telegram", "bale")
    ):
        raise _unauthenticated("Not a press of an approval button")
    return ChatPress(
        id=claims["jti"],
        sub=str(claims["sub"]),
        approval_id=claims["approval_id"],
        version=claims["version"],
        approve=claims["decision"] == "approved",
        via=claims["via"],
    )


async def current_principal(
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    x_resana_org: Annotated[str | None, Header()] = None,
) -> Principal:
    if creds is None:
        raise _unauthenticated("Authentication required")
    return await verify(creds.credentials, x_resana_org)


CurrentPrincipal = Annotated[Principal, Depends(current_principal)]


def check_scope(principal: Principal, scope: str) -> None:
    if scope not in principal.scopes:
        raise HTTPException(403, f"Missing scope {scope}")


def require_person(scope: str, *, human_only: bool = False) -> Callable[..., Awaitable[Principal]]:
    """A signed-in person acting for themselves. ``human_only`` also refuses agents acting for them."""

    async def dependency(principal: CurrentPrincipal) -> Principal:
        check_scope(principal, scope)
        if principal.kind == "service" or (human_only and not principal.is_human):
            raise HTTPException(403, "Only a person can do this")
        return principal

    return dependency


def require_service(scope: str) -> Callable[..., Awaitable[Principal]]:
    """Core or a sibling product calling with its own client credentials, never a person's token."""

    async def dependency(principal: CurrentPrincipal) -> Principal:
        check_scope(principal, scope)
        if principal.kind != "service":
            raise HTTPException(403, "Only a Resana service can do this")
        return principal

    return dependency
