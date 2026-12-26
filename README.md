# devtools-mcp

[![CI](https://github.com/Kingsayri21/devtools-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/Kingsayri21/devtools-mcp/actions)
![python](https://img.shields.io/badge/python-3.11%2B-blue) ![license](https://img.shields.io/badge/license-MIT-green)

A **secure, extensible Model Context Protocol server** that lets AI agents work with real
developer tools - GitHub analysis, code search, documentation RAG, dependency and vulnerability
analysis, read-only SQL and sandboxed test execution - behind authentication, scope-based
authorization, rate limiting, auditing and metrics.

> Built to answer one question: *what does it take to give an agent real tools safely?*

## Highlights

- **13 tools, one choke point.** Every tool is wrapped by `guarded(name, scope)`: deny-by-default
  authorization, error masking, audit log, metrics. A test fails if any tool escapes it.
- **Defense in depth, tested.** Engine-level read-only SQL (SQLite authorizer, not regex), symlink-proof
  path handling, secret-file denylist, network-less Docker test sandbox, JWT with forced
  `exp/sub/iss/aud`, brute-force throttling.
- **Two transports.** stdio for local clients (Claude Desktop, Inspector); stateless streamable HTTP
  with JWT/JWKS auth for remote and cloud deployment.
- **Production hygiene.** Typed config, JSON logs with request ids, Prometheus metrics, health probe,
  non-root hardened container, Terraform for Cloud Run, CI with lint/type/test/eval/security scans.

## What I verified

| Check | Result |
|---|---|
| Unit and integration tests (`pytest`) | 80+ tests, 1 platform skip (symlinks on Windows) |
| Static typing (`mypy --strict`) | clean |
| Lint and format (`ruff`) | clean |
| End-to-end eval (`python evals/run_evals.py`): real server over stdio, 8 agent-style scenarios | 8/8 pass |
| Structural test: every registered tool is `guarded` with a known scope | enforced in CI |
| Real client check | connected and used from Claude Desktop |

The eval caught a real bug that unit tests missed (a reserved `LogRecord` field crashed every tool
call once logging was enabled). It now has a regression test.

## Tools

| Group (enabled by) | Tools | Scope |
|---|---|---|
| GitHub (always) | `get_repo_summary`, `list_open_pull_requests` | `repo:read` |
| Code (`WORKSPACE_ROOT`) | `search_code`, `read_file` | `code:search`, `code:read` |
| Dependencies (`WORKSPACE_ROOT`) | `analyze_dependencies`, `check_vulnerabilities` (OSV) | `deps:read` |
| Docs / RAG (`DOCS_DIR`) | `search_docs` (hybrid BM25 + embeddings), `read_doc`, resource `docs://index` | `docs:read` |
| Database (`DATABASE_PATH`) | `list_tables`, `describe_table`, `query_database` | `db:query` |
| Tests (`ENABLE_TEST_RUNNER`) | `run_tests` (Docker sandbox) | `tests:run` |
| Prompts | `code_review`, `dependency_audit`, `incident_triage` | - |
| Ops | `/healthz` (public), `/metrics` | `metrics:read` |

## Architecture

```
client --HTTPS/JWT--> SecurityMiddleware (request id, bearer auth, path scopes, rate limit,
                      auth-failure throttle, security headers)
                          |
                      FastMCP (streamable HTTP, stateless)   <-- stdio for local clients
                          |
                      guard.guarded(name, scope)   authorize -> run -> mask errors -> audit -> metrics
                          |
                      tools/ (thin, validated) -> services/ (GitHub, workspace, OSV, SQL, Docker)
                                               -> rag/      (chunker, BM25, docs index)
```

### Design decisions

| Decision | Why |
|---|---|
| Authorization lives in one decorator, not in each tool | New tools cannot forget it; a test enforces this |
| SQL safety via SQLite's authorizer callback | The engine rejects non-SELECT operations; no fragile query parsing |
| Services have no MCP imports | Unit-testable without a server; reusable behind other transports |
| Tool groups register only when configured | Smallest possible attack surface by default |
| Stateless HTTP | Horizontal scaling on Cloud Run/ECS without sticky sessions |
| BM25 first, embeddings later | A strong, dependency-free baseline; the search surface is retriever-agnostic |
| HTTP mode fails closed | The server refuses to start without complete JWT configuration |

## Quickstart

```bash
python -m venv .venv && source .venv/bin/activate        # Windows: .\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
ruff check . && mypy && pytest -q
python evals/run_evals.py
devtools-mcp                                              # stdio
```

Claude Desktop config (use your own absolute paths):

```json
{ "mcpServers": { "devtools": {
  "command": "/path/to/.venv/bin/devtools-mcp",
  "env": { "DEVTOOLS_WORKSPACE_ROOT": "/path/to/project", "DEVTOOLS_DOCS_DIR": "/path/to/docs" }
} } }
```

Remote HTTP with JWT:

```bash
export DEVTOOLS_TRANSPORT=streamable-http DEVTOOLS_JWT_ISSUER=devtools-mcp \
       DEVTOOLS_JWT_AUDIENCE=devtools-mcp-clients DEVTOOLS_JWT_SECRET=$(openssl rand -hex 32)
devtools-mcp &
TOKEN=$(devtools-mcp-token --sub alice --scopes "repo:read code:search metrics:read")
curl -H "Authorization: Bearer $TOKEN" localhost:8000/metrics
```

For production use an identity provider: `DEVTOOLS_JWT_JWKS_URL` with `DEVTOOLS_JWT_ALGORITHMS=RS256`.
Containers: `docker compose up --build`. Cloud Run: `deploy/cloudrun/`. See `.env.example` for all settings.

## Retrieval (RAG)

`search_docs` runs **hybrid retrieval**: BM25 keyword ranking and embedding similarity are fused with
Reciprocal Rank Fusion, so exact identifiers and loosely worded questions both work.

| Mode | Best for |
|---|---|
| `hybrid` (default) | most questions |
| `keyword` | exact terms, error codes, identifiers |
| `semantic` | different wording, typos |

- **Offline by default.** The built-in `hashing` embedder needs no downloads or API keys. It is
  lexical (typos, word forms), not a semantic model.
- **Real semantic model, opt-in.** `pip install -e ".[embeddings]"` and set
  `DEVTOOLS_EMBEDDER=fastembed` (default model `BAAI/bge-small-en-v1.5`, downloaded on first use).
- **Measured, not assumed.** `python evals/run_retrieval_eval.py` compares keyword, semantic and
  hybrid on 36 labeled queries, and CI fails on regressions. Results and caveats:
  [`docs/retrieval-eval.md`](docs/retrieval-eval.md).
- **Cheap re-indexing.** Embeddings are cached by content hash, so only changed chunks are re-embedded.

### Measured results

36 labeled queries, MRR@5 (1.0 is perfect), using a real local model (`BAAI/bge-small-en-v1.5` via fastembed).

| Query type | Keyword (BM25) | Semantic | Hybrid (RRF) |
|---|---|---|---|
| All queries | 0.654 | 0.739 | **0.751** |
| Exact terms | 1.000 | 0.958 | **1.000** |
| Paraphrased | 0.419 | 0.614 | **0.628** |
| Typos | 0.542 | **0.646** | 0.625 |

Hybrid puts the right passage first most often (Hit@1 0.69 vs 0.61 for keyword) and never loses on
exact-term queries; pure semantic search has slightly better recall at k=3-5 on this set. With only 36
queries, differences below about 0.03 MRR are within noise. Full tables:
[`docs/retrieval-eval-fastembed.md`](docs/retrieval-eval-fastembed.md) (real model) and
[`docs/retrieval-eval.md`](docs/retrieval-eval.md) (offline baseline that CI runs).

## Security

Threats, mitigations and the tests that verify each one: [`docs/threat-model.md`](docs/threat-model.md).
Reporting: [`SECURITY.md`](SECURITY.md).

## Observability

JSON logs on stderr with request ids; audit events on logger `devtools.audit` (arguments redacted);
Prometheus metrics `devtools_tool_calls_total`, `devtools_tool_latency_seconds`,
`devtools_auth_failures_total`, `devtools_rate_limited_total`.

## Roadmap

- [x] Foundation, security core, read tools, BM25 RAG, SQL gateway, test sandbox, observability, deploy, evals
- [x] Hybrid retrieval (BM25 + embeddings, RRF) with a retrieval eval
- [ ] pgvector backend for large corpora
- [ ] Redis-backed rate limiting for multi-replica fairness
- [ ] Postgres gateway, OpenTelemetry traces, LLM-driven agent evals

## License

MIT. See [`LICENSE`](LICENSE). Contribution guide: [`CONTRIBUTING.md`](CONTRIBUTING.md).
