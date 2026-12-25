# Threat model (living document)

Assets: upstream credentials (GitHub token), workspace source and docs, the database, the host
running the test sandbox. Actors: legitimate agents/users, a *compromised or prompt-injected*
agent (the most important adversary), unauthenticated network attackers.

| # | Threat | Mitigation | Verified by |
|---|---|---|---|
| 1 | Unauthenticated remote access | HTTP server **refuses to start** without full JWT config; every non-public path requires a valid bearer token (exp/sub/iss/aud required, `none` alg rejected, 32-char secret minimum) | `tests/test_auth.py` |
| 2 | Token brute force / credential stuffing | Failed-auth throttling per client IP (429 + Retry-After) | `test_failed_auth_is_throttled` |
| 3 | Abuse / DoS by an authenticated client | Per-subject token bucket; request timeouts; row, size, result and scan caps everywhere | `test_rate_limit_per_subject`, workspace/db tests |
| 4 | Privilege escalation across tools | Deny-by-default scope check in a single choke point (`guard.guarded`) wrapping *every* tool and resource; scopes come only from the verified token | `test_guard_denies_without_scope`, eval `t_db_denied_without_scope` |
| 5 | Prompt injection via fetched content (READMEs, PR titles, files, DB cells) | Tool descriptions label output as untrusted; content never influences authorization (scopes derive from the token alone); read-only tools by default; high-risk tools need explicit scopes | design + descriptions |
| 6 | Path traversal / symlink escape | All paths resolved and checked against the workspace root; symlinks never followed; strict owner/repo regexes for API paths | `test_path_traversal_blocked`, `test_symlink_escape_blocked`, `test_repo_ref_rejects_malicious_input` |
| 7 | Secret exfiltration through code/doc tools | Secret-looking files (`.env`, keys, credentials...) are never searched, indexed or read; binaries skipped | `test_search_never_returns_secrets`, eval `t_secret_never_exposed` |
| 8 | SQL injection / destructive SQL / DoS | Engine-level authorizer allows only SELECT/READ/FUNCTION; read-only open mode; single statement; length, value-size, row and time limits; table names validated | `tests/test_database.py` |
| 9 | Sandbox escape / resource abuse via test runner | Disabled by default; Docker with no network, read-only FS and source mount, non-root, caps dropped, memory/CPU/PID limits, hard timeout + kill; selector injection blocked | `tests/test_testrunner.py` |
| 10 | Secret leakage in logs/errors | Tokens held as `SecretStr`; audit arguments redacted and truncated; internal errors masked to a generic message with request-id correlation | `test_redact.py`, `test_guard_masks_unexpected_errors` |
| 11 | Log injection | Client-supplied request ids accepted only if they match a strict charset | `test_hostile_request_id_is_replaced` |
| 12 | Dependency/supply-chain compromise | `pip-audit`, `bandit`, `gitleaks` in CI; minimal pinned-by-lock container build; non-root image | CI |
| 13 | Poisoned documents / indirect prompt injection through retrieved passages | Search output carries `untrusted: true` and an explicit notice; tool description repeats it; retrieval results never influence authorization (scopes come only from the token) | `test_results_are_labelled_untrusted_and_describe_the_retriever` |
| 14 | Index resource exhaustion (huge corpora, repeated rebuilds, embedding cost) | `max_files`, `max_file_bytes` and `max_chunks` caps (index reports `truncated`); embeddings cached by content hash; rebuilds serialized by a lock and published as an atomic snapshot | `test_chunk_cap_marks_index_truncated`, `test_embedding_cache_only_embeds_changed_chunks`, `test_concurrent_searches_and_rebuilds_are_safe` |
| 15 | Model supply chain (embedding weights downloaded at runtime) | Default embedder needs no downloads; `fastembed` is an opt-in extra with a pinned default model name; weights are fetched once and cached locally | design; documented in README |

## Known gaps / next steps
- Retrieval quality on real, domain-specific corpora is unmeasured: the bundled query set is small and author-written (see `docs/retrieval-eval.md`).
- Exact (brute-force) vector search is fine for tens of thousands of chunks; use pgvector/ANN beyond that.
- Rate limiting is per-process; use a shared store (Redis) for multi-replica fairness.
- Run `search_code`/RAG over *authorized* repositories only; add per-principal workspace roots for multi-tenant use.
- No SIEM export yet: audit events are structured JSON on stderr (logger `devtools.audit`).
- The Docker test runner assumes a trusted host; use gVisor/Firecracker for hostile code.
