"""The single choke point every tool passes through.

authorize (deny by default) -> run -> map errors -> audit -> metrics.
Unexpected exceptions are logged with a traceback but never leak details to the agent.
"""

import logging
import time
from collections.abc import Awaitable, Callable
from functools import wraps
from typing import ParamSpec, TypeVar

from devtools_mcp.auth import policy
from devtools_mcp.errors import DevToolsError, PermissionDeniedError
from devtools_mcp.observability import audit, metrics

P = ParamSpec("P")
R = TypeVar("R")
logger = logging.getLogger(__name__)


def guarded(
    name: str, scope: str
) -> Callable[[Callable[P, Awaitable[R]]], Callable[P, Awaitable[R]]]:
    def decorator(fn: Callable[P, Awaitable[R]]) -> Callable[P, Awaitable[R]]:
        @wraps(fn)
        async def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            principal = policy.resolve_principal()
            started = time.perf_counter()
            outcome = "ok"
            try:
                if not principal.has(scope):
                    raise PermissionDeniedError(f"Missing required scope: {scope}")
                return await fn(*args, **kwargs)
            except DevToolsError as exc:
                outcome = type(exc).__name__
                raise
            except Exception as exc:
                outcome = "InternalError"
                logger.exception("tool_unexpected_error", extra={"tool": name})
                raise DevToolsError() from exc
            finally:
                elapsed = time.perf_counter() - started
                metrics.TOOL_CALLS.labels(tool=name, outcome=outcome).inc()
                metrics.TOOL_LATENCY.labels(tool=name).observe(elapsed)
                audit.record_tool_call(
                    subject=principal.subject,
                    tool=name,
                    args=dict(kwargs),
                    outcome=outcome,
                    duration_ms=elapsed * 1000,
                )

        # Introspectable markers: tests assert every registered tool carries them.
        wrapper.__dict__["guard_scope"] = scope
        wrapper.__dict__["guard_name"] = name
        return wrapper

    return decorator
