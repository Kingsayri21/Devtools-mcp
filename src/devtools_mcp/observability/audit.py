"""Audit trail: who called which tool, with redacted arguments, and what happened."""

import logging
from typing import Any

from devtools_mcp.observability.redact import redact

_audit = logging.getLogger("devtools.audit")
_log = logging.getLogger(__name__)


def record_tool_call(
    *, subject: str, tool: str, args: dict[str, Any], outcome: str, duration_ms: float
) -> None:
    # NOTE: "args" is a reserved LogRecord attribute, so the field is named "tool_args".
    try:
        _audit.info(
            "tool_call",
            extra={
                "audit": True,
                "subject": subject,
                "tool": tool,
                "tool_args": redact(args),
                "outcome": outcome,
                "duration_ms": round(duration_ms, 2),
            },
        )
    except Exception:  # an audit failure must be loud but must never break the tool call
        _log.exception("audit_write_failed", extra={"tool": tool})
