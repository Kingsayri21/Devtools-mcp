"""Pure-ASGI security middleware for the HTTP transport.

Pure ASGI (not BaseHTTPMiddleware) so streaming responses and contextvars are not disturbed.
Responsibilities: request ids, bearer authentication, path-level scopes, rate limiting,
brute-force throttling of failed auth, and baseline security headers.
"""

import json
import re
import uuid
from collections.abc import Awaitable, Callable, Iterable, MutableMapping
from typing import Any

from devtools_mcp.auth.jwt_verifier import TokenVerifier
from devtools_mcp.auth.policy import SCOPE_ATTR, principal_var
from devtools_mcp.errors import AuthenticationError
from devtools_mcp.observability.logging import request_id_var
from devtools_mcp.observability.metrics import AUTH_FAILURES, RATE_LIMITED
from devtools_mcp.security.ratelimit import TokenBucketLimiter

Scope = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[MutableMapping[str, Any]]]
Send = Callable[[MutableMapping[str, Any]], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]

_RID = re.compile(r"^[A-Za-z0-9._-]{8,64}$")
_SECURITY_HEADERS = [
    (b"x-content-type-options", b"nosniff"),
    (b"cache-control", b"no-store"),
]


class SecurityMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        *,
        verifier: TokenVerifier,
        limiter: TokenBucketLimiter,
        fail_limiter: TokenBucketLimiter,
        public_paths: Iterable[str] = (),
        path_scopes: dict[str, str] | None = None,
        trusted_proxy_hops: int = 0,
    ) -> None:
        self.app = app
        self.verifier = verifier
        self.limiter = limiter
        self.fail_limiter = fail_limiter
        self.public_paths = frozenset(public_paths)
        self.path_scopes = path_scopes or {}
        self.hops = trusted_proxy_hops

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        rid = self._request_id(scope)
        rid_token = request_id_var.set(rid)
        send = self._decorate(send, rid)
        try:
            if scope.get("path", "") in self.public_paths:
                await self.app(scope, receive, send)
                return

            ip = self._client_ip(scope)
            token = self._bearer(scope)
            if token is None:
                await self._auth_failed(send, ip, "missing_token", "Bearer token required.")
                return
            try:
                principal = self.verifier.verify(token)
            except AuthenticationError as exc:
                await self._auth_failed(send, ip, "invalid_token", exc.public_message)
                return

            required = self.path_scopes.get(scope.get("path", ""))
            if required and not principal.has(required):
                await self._json(
                    send, 403, {"error": "forbidden", "detail": f"Requires {required}"}
                )
                return

            decision = self.limiter.check(principal.subject)
            if not decision.allowed:
                RATE_LIMITED.labels(kind="subject").inc()
                await self._too_many(send, decision.retry_after)
                return

            scope[SCOPE_ATTR] = principal
            ctx_token = principal_var.set(principal)
            try:
                await self.app(scope, receive, send)
            finally:
                principal_var.reset(ctx_token)
        finally:
            request_id_var.reset(rid_token)

    # --- helpers -------------------------------------------------------------------------
    @staticmethod
    def _request_id(scope: Scope) -> str:
        for name, value in scope.get("headers", []):
            if name == b"x-request-id":
                candidate = value.decode("latin-1")
                if _RID.fullmatch(candidate):
                    return str(candidate)
        return uuid.uuid4().hex

    @staticmethod
    def _bearer(scope: Scope) -> str | None:
        for name, value in scope.get("headers", []):
            if name == b"authorization":
                parts = value.decode("latin-1").split(" ", 1)
                if len(parts) == 2 and parts[0].lower() == "bearer" and parts[1].strip():
                    return str(parts[1].strip())
        return None

    def _client_ip(self, scope: Scope) -> str:
        if self.hops > 0:
            for name, value in scope.get("headers", []):
                if name == b"x-forwarded-for":
                    chain = [p.strip() for p in value.decode("latin-1").split(",") if p.strip()]
                    if len(chain) >= self.hops:
                        return str(chain[-self.hops][:64])
        client = scope.get("client")
        return str(client[0]) if client else "unknown"

    async def _auth_failed(self, send: Send, ip: str, reason: str, detail: str) -> None:
        AUTH_FAILURES.labels(reason=reason).inc()
        decision = self.fail_limiter.check(ip)
        if not decision.allowed:
            RATE_LIMITED.labels(kind="auth_failure").inc()
            await self._too_many(send, decision.retry_after)
            return
        await self._json(
            send,
            401,
            {"error": "unauthorized", "detail": detail},
            [(b"www-authenticate", b'Bearer realm="devtools-mcp"')],
        )

    async def _too_many(self, send: Send, retry_after: float) -> None:
        wait = str(max(1, int(retry_after + 0.999))).encode()
        await self._json(send, 429, {"error": "rate_limited"}, [(b"retry-after", wait)])

    @staticmethod
    async def _json(
        send: Send,
        status: int,
        body: dict[str, Any],
        headers: list[tuple[bytes, bytes]] | None = None,
    ) -> None:
        payload = json.dumps(body).encode()
        await send(
            {
                "type": "http.response.start",
                "status": status,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(payload)).encode()),
                    *(headers or []),
                ],
            }
        )
        await send({"type": "http.response.body", "body": payload})

    @staticmethod
    def _decorate(send: Send, rid: str) -> Send:
        async def wrapped(message: MutableMapping[str, Any]) -> None:
            if message["type"] == "http.response.start":
                message = dict(message)
                present = {k.lower() for k, _ in message.get("headers", [])}
                extra = [(k, v) for k, v in _SECURITY_HEADERS if k not in present]
                message["headers"] = [
                    *message.get("headers", []),
                    (b"x-request-id", rid.encode()),
                    *extra,
                ]
            await send(message)

        return wrapped
