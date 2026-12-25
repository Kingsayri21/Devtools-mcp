"""Applies the small edits to pyproject.toml and README.md that a file overlay cannot.

Safe to run more than once; run from the project root:  python scripts/apply_rag_upgrade.py
"""

from pathlib import Path

README_SECTION = """## Retrieval (RAG)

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

"""


def edit(path: str, label: str, fn) -> None:
    p = Path(path)
    if not p.exists():
        print(f"SKIP  {path}: not found")
        return
    before = p.read_text(encoding="utf-8")
    after = fn(before)
    if after == before:
        print(f"ok    {label}: already applied or pattern not found")
        return
    p.write_text(after, encoding="utf-8", newline="\n")
    print(f"DONE  {label}")


def pyproject(s: str) -> str:
    if "embeddings = [" not in s and "dev = [" in s:
        s = s.replace("dev = [", 'embeddings = [\n    "fastembed>=0.3",\n]\ndev = [', 1)
    if "fastembed.*" not in s:
        s += (
            '\n[[tool.mypy.overrides]]\nmodule = ["fastembed", "fastembed.*"]\n'
            "ignore_missing_imports = true\n"
        )
    return s


def readme(s: str) -> str:
    s = s.replace("`search_docs` (BM25)", "`search_docs` (hybrid BM25 + embeddings)")
    if "## Retrieval (RAG)" not in s and "## Security" in s:
        s = s.replace("## Security", README_SECTION + "## Security", 1)
    return s.replace(
        "- [ ] Embeddings + pgvector hybrid retrieval (RRF)",
        "- [x] Hybrid retrieval (BM25 + embeddings, RRF) with a retrieval eval\n"
        "- [ ] pgvector backend for large corpora",
    )


edit("pyproject.toml", "pyproject.toml (optional 'embeddings' extra, mypy override)", pyproject)
edit("README.md", "README.md (retrieval section, tool table, roadmap)", readme)
