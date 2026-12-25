from devtools_mcp.observability.redact import redact


def test_redacts_sensitive_keys_recursively_and_truncates():
    out = redact(
        {"query": "x" * 500, "api_key": "k", "nested": {"Authorization": "Bearer z", "ok": 1}}
    )
    assert out["api_key"] == "[REDACTED]"
    assert out["nested"]["Authorization"] == "[REDACTED]" and out["nested"]["ok"] == 1
    assert len(out["query"]) == 201
