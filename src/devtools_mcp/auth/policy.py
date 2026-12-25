"""Principals and scope resolution.

A request's identity is resolved in this order:
  1. the principal attached by the HTTP security middleware (verified JWT),
  2. for stdio, the local-user principal with scopes from DEVTOOLS_LOCAL_SCOPES,
  3. otherwise ANONYMOUS (no scopes => every tool is denied).
"""

import logging
from contextvars import ContextVar
from dataclasses import dataclass, field

from devtools_mcp.config import get_settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Principal:
    subject: str
    scopes: frozenset[str] = field(default_factory=frozenset)

    def has(self, scope: str) -> bool:
        return scope in self.scopes


ANONYMOUS = Principal(subject="anonymous")
principal_var: ContextVar[Principal | None] = ContextVar("principal", default=None)
SCOPE_ATTR = "devtools_principal"  # key in the ASGI scope


def resolve_principal() -> Principal:
    current = principal_var.get()
    if current is not None:
        return current

    try:
        from mcp.server.lowlevel.server import request_ctx

        request = request_ctx.get().request
    except (LookupError, ImportError, AttributeError):
        request = None

    if request is not None:  # an HTTP request: only a verified principal counts
        found = request.scope.get(SCOPE_ATTR)
        return found if isinstance(found, Principal) else ANONYMOUS

    settings = get_settings()
    if settings.transport == "stdio":
        return Principal(subject="local", scopes=settings.local_scope_set)
    return ANONYMOUS
