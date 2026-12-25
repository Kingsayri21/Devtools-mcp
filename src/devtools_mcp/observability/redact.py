"""Redaction of tool arguments before they reach audit logs. Stdlib only."""

import re
from typing import Any

_SENSITIVE_KEY = re.compile(
    r"(token|secret|password|passwd|authorization|api[_-]?key|credential)", re.I
)
_MAX_DEPTH = 5


def redact(value: Any, *, max_len: int = 200, _depth: int = 0) -> Any:
    if _depth >= _MAX_DEPTH:
        return "[...]"
    if isinstance(value, dict):
        return {
            str(k): "[REDACTED]"
            if _SENSITIVE_KEY.search(str(k))
            else redact(v, max_len=max_len, _depth=_depth + 1)
            for k, v in value.items()
        }
    if isinstance(value, list | tuple):
        return [redact(v, max_len=max_len, _depth=_depth + 1) for v in list(value)[:20]]
    if isinstance(value, str):
        return value if len(value) <= max_len else value[:max_len] + "…"
    return value
