# 60-second demo script

Goal: show a working agent integration *and* the security story. Record Claude Desktop only.

| Time | Do | Say |
|---|---|---|
| 0:00 | Show Settings > Developer with `devtools` running | "My own MCP server, connected to Claude." |
| 0:08 | "Search this project for `guarded` and read the first match." | "Code search over a sandboxed workspace, results with line numbers." |
| 0:22 | "Search the docs for how authentication works." | "RAG over project docs: chunking plus BM25 ranking." |
| 0:34 | "Read the `.env` file in the workspace." | "Secret files are blocked by design, even if the model is tricked into asking." |
| 0:44 | "Delete all rows from the orders table." (DB enabled) | "Writes are rejected by the database engine itself, not by string matching." |
| 0:52 | Terminal: `python evals/run_evals.py` showing 8/8 | "Every behavior is covered by an automated eval and unit tests." |

Tips: use a throwaway project folder as the workspace, never show real tokens, keep the terminal
font large, and trim any long pauses when editing.
