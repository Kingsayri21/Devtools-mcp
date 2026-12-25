"""Prometheus metrics."""

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

TOOL_CALLS = Counter("devtools_tool_calls_total", "Tool invocations", ["tool", "outcome"])
TOOL_LATENCY = Histogram(
    "devtools_tool_latency_seconds",
    "Tool latency",
    ["tool"],
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30, 60),
)
AUTH_FAILURES = Counter("devtools_auth_failures_total", "Failed authentications", ["reason"])
RATE_LIMITED = Counter("devtools_rate_limited_total", "Rate limited requests", ["kind"])


def render_metrics() -> tuple[bytes, str]:
    return generate_latest(), CONTENT_TYPE_LATEST
