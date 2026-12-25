import time

import httpx
import jwt
import pytest

from devtools_mcp.auth.jwt_verifier import TokenVerifier
from devtools_mcp.auth.middleware import SecurityMiddleware
from devtools_mcp.auth.policy import SCOPE_ATTR, Principal
from devtools_mcp.errors import AuthenticationError, ConfigurationError
from devtools_mcp.security.ratelimit import TokenBucketLimiter

SECRET = "s" * 40
ISS, AUD = "issuer", "audience"


def token(**over):
    now = int(time.time())
    claims = {
        "sub": "alice",
        "iss": ISS,
        "aud": AUD,
        "iat": now,
        "exp": now + 300,
        "scope": "repo:read metrics:read",
    }
    claims.update(over)
    claims = {k: v for k, v in claims.items() if v is not None}
    return jwt.encode(claims, SECRET, algorithm="HS256")


def verifier():
    return TokenVerifier(
        secret=SECRET, jwks_url=None, issuer=ISS, audience=AUD, algorithms=["HS256"]
    )


def test_valid_token_yields_principal():
    p = verifier().verify(token())
    assert p.subject == "alice" and p.has("repo:read") and not p.has("db:query")


@pytest.mark.parametrize(
    "bad",
    [
        token(exp=int(time.time()) - 600),
        token(aud="other"),
        token(iss="evil"),
        token(sub=None),
        token(exp=None),
        "garbage",
        jwt.encode({"sub": "x"}, "wrong" * 10, algorithm="HS256"),
    ],
)
def test_invalid_tokens_rejected(bad):
    with pytest.raises(AuthenticationError):
        verifier().verify(bad)


def test_alg_none_token_rejected():
    forged = jwt.encode(
        {"sub": "x", "iss": ISS, "aud": AUD, "exp": int(time.time()) + 60}, None, algorithm="none"
    )
    with pytest.raises(AuthenticationError):
        verifier().verify(forged)


def test_misconfiguration_fails_closed():
    with pytest.raises(ConfigurationError):
        TokenVerifier(secret=None, jwks_url=None, issuer=ISS, audience=AUD, algorithms=["HS256"])
    with pytest.raises(ConfigurationError):
        TokenVerifier(secret=SECRET, jwks_url=None, issuer=None, audience=AUD, algorithms=["HS256"])


def build_app(rate=100, burst=100):
    seen = {}

    async def app(scope, receive, send):
        seen["principal"] = scope.get(SCOPE_ATTR)
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    mw = SecurityMiddleware(
        app,
        verifier=verifier(),
        limiter=TokenBucketLimiter(rate, burst),
        fail_limiter=TokenBucketLimiter(0.001, 3),
        public_paths={"/healthz"},
        path_scopes={"/metrics": "metrics:read"},
    )
    return mw, seen


async def call(mw, path="/mcp", headers=None):
    transport = httpx.ASGITransport(app=mw)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
        return await c.get(path, headers=headers or {})


async def test_public_path_needs_no_auth():
    mw, _ = build_app()
    assert (await call(mw, "/healthz")).status_code == 200


async def test_missing_and_bad_token_get_401():
    mw, _ = build_app()
    r = await call(mw)
    assert r.status_code == 401 and "bearer" in r.headers["www-authenticate"].lower()
    assert (await call(mw, headers={"Authorization": "Bearer nope"})).status_code == 401


async def test_valid_token_passes_principal_and_adds_headers():
    mw, seen = build_app()
    r = await call(mw, headers={"Authorization": f"Bearer {token()}"})
    assert r.status_code == 200 and isinstance(seen["principal"], Principal)
    assert r.headers["x-content-type-options"] == "nosniff" and "x-request-id" in r.headers


async def test_path_scope_enforced():
    mw, _ = build_app()
    ok = await call(mw, "/metrics", {"Authorization": f"Bearer {token()}"})
    denied = await call(mw, "/metrics", {"Authorization": f"Bearer {token(scope='repo:read')}"})
    assert ok.status_code == 200 and denied.status_code == 403


async def test_rate_limit_per_subject():
    mw, _ = build_app(rate=0.001, burst=2)
    h = {"Authorization": f"Bearer {token()}"}
    codes = [(await call(mw, headers=h)).status_code for _ in range(4)]
    assert codes == [200, 200, 429, 429]


async def test_failed_auth_is_throttled():
    mw, _ = build_app()
    codes = [(await call(mw)).status_code for _ in range(6)]
    assert codes[:3] == [401, 401, 401] and codes[-1] == 429


async def test_hostile_request_id_is_replaced():
    mw, _ = build_app()
    r = await call(mw, "/healthz", {"X-Request-ID": "bad id with spaces!"})
    assert r.headers["x-request-id"] != "bad id with spaces!"
