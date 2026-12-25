"""Retrieval evaluation: keyword (BM25) vs semantic (embeddings) vs hybrid (RRF).

Offline and deterministic with the default `hashing` embedder, so it runs in CI.
Use `--embedder fastembed` (pip install 'devtools-mcp[embeddings]') to measure a real semantic model.

    python evals/run_retrieval_eval.py                        # print tables
    python evals/run_retrieval_eval.py --check                # fail on regression (CI)
    python evals/run_retrieval_eval.py --write-report docs/retrieval-eval.md
"""

import argparse
import json
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from devtools_mcp.rag.embeddings import make_embedder
from devtools_mcp.rag.index import DocsIndex

HERE = Path(__file__).parent / "retrieval"
MODES = ("keyword", "semantic", "hybrid")
K = 5


@dataclass
class Stats:
    ranks: list[int | None] = field(default_factory=list)  # 1-based rank of first relevant hit
    latencies_ms: list[float] = field(default_factory=list)

    def hit(self, k: int) -> float:
        return sum(1 for r in self.ranks if r is not None and r <= k) / len(self.ranks)

    def mrr(self) -> float:
        return sum(1.0 / r for r in self.ranks if r is not None) / len(self.ranks)


def evaluate(embedder_kind: str, model: str) -> tuple[dict[str, dict[str, Stats]], float, int]:
    queries = json.loads((HERE / "queries.json").read_text(encoding="utf-8"))
    index = DocsIndex(HERE / "corpus", embedder=make_embedder(embedder_kind, model))
    started = time.perf_counter()
    index.refresh(force=True)
    build_s = time.perf_counter() - started

    results: dict[str, dict[str, Stats]] = {m: {"all": Stats()} for m in MODES}
    for item in queries:
        relevant = {tuple(r) for r in item["relevant"]}
        for mode in MODES:
            t0 = time.perf_counter()
            hits = index.search(item["q"], top_k=K, mode=mode)
            elapsed = (time.perf_counter() - t0) * 1000
            rank = next(
                (i for i, h in enumerate(hits, 1) if (h["source"], h["heading"]) in relevant), None
            )
            for bucket in ("all", item["category"]):
                stats = results[mode].setdefault(bucket, Stats())
                stats.ranks.append(rank)
                stats.latencies_ms.append(elapsed)
    return results, build_s, len(queries)


def table(results: dict[str, dict[str, Stats]], bucket: str) -> list[str]:
    lines = ["| mode | Hit@1 | Hit@3 | Hit@5 | MRR@5 |", "|---|---|---|---|---|"]
    for mode in MODES:
        s = results[mode][bucket]
        lines.append(
            f"| {mode} | {s.hit(1):.2f} | {s.hit(3):.2f} | {s.hit(5):.2f} | {s.mrr():.3f} |"
        )
    return lines


def render(results, build_s: float, n: int, embedder: str, model: str) -> str:
    label = embedder if embedder == "hashing" else f"{embedder} ({model})"
    out = [
        f"# Retrieval evaluation ({label})",
        "",
        f"{n} labeled queries over a 10-document, 40-section corpus (`evals/retrieval/`). "
        f"A hit means the labeled section is within the top {K} results.",
        f"Index build (chunk + BM25 + embed): {build_s * 1000:.0f} ms.",
        "",
        "## Overall",
        "",
        *table(results, "all"),
    ]
    for cat, blurb in (
        ("exact", "query shares key terms with the answer"),
        ("paraphrase", "different vocabulary, same meaning"),
        ("typo", "misspelled or inflected words"),
    ):
        out += ["", f"## {cat} queries ({blurb})", "", *table(results, cat)]
    lat = {
        m: sum(results[m]["all"].latencies_ms) / len(results[m]["all"].latencies_ms) for m in MODES
    }
    out += ["", "Mean query latency: " + ", ".join(f"{m} {lat[m]:.2f} ms" for m in MODES) + "."]
    out += [
        "",
        "## How to read this",
        "",
        "- The default `hashing` embedder is lexical (word, bigram and character n-gram features). "
        "It helps with typos and word forms but cannot match true synonyms, so the paraphrase rows "
        "show little gain. Run with `--embedder fastembed` to measure a real semantic model.",
        "- The query set is small and written by the project author. Treat it as a regression test "
        "for retrieval quality, not as a general benchmark.",
    ]
    return "\n".join(out) + "\n"


def check(results) -> list[str]:
    limits = json.loads((HERE / "thresholds.json").read_text(encoding="utf-8"))
    problems = []
    hybrid, keyword = results["hybrid"]["all"], results["keyword"]["all"]
    if hybrid.mrr() < limits["hybrid_mrr_min"]:
        problems.append(f"hybrid MRR {hybrid.mrr():.3f} < floor {limits['hybrid_mrr_min']}")
    if hybrid.hit(3) < limits["hybrid_hit3_min"]:
        problems.append(f"hybrid Hit@3 {hybrid.hit(3):.2f} < floor {limits['hybrid_hit3_min']}")
    if hybrid.mrr() < keyword.mrr() - limits["max_loss_vs_keyword"]:
        problems.append("hybrid is worse than keyword-only beyond the allowed margin")
    for cat, floor in limits["category_hybrid_mrr_min"].items():
        if results["hybrid"][cat].mrr() < floor:
            problems.append(f"hybrid MRR on '{cat}' queries below {floor}")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--embedder", default="hashing", choices=["hashing", "fastembed"])
    ap.add_argument("--model", default="BAAI/bge-small-en-v1.5")
    ap.add_argument("--check", action="store_true", help="exit 1 if quality regresses")
    ap.add_argument("--write-report", type=Path)
    args = ap.parse_args()

    results, build_s, n = evaluate(args.embedder, args.model)
    report = render(results, build_s, n, args.embedder, args.model)
    print(report)
    if args.write_report:
        args.write_report.write_text(report, encoding="utf-8", newline="\n")
        print(f"wrote {args.write_report}")
    if args.check:
        problems = check(results)
        for p in problems:
            print("FAIL:", p)
        print("retrieval check:", "FAILED" if problems else "passed")
        return 1 if problems else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
