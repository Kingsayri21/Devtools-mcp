# Retrieval evaluation (fastembed (BAAI/bge-small-en-v1.5))

36 labeled queries over a 10-document, 40-section corpus (`evals/retrieval/`). A hit means the labeled section is within the top 5 results.
Index build (chunk + BM25 + embed): 837 ms.

## Overall

| mode | Hit@1 | Hit@3 | Hit@5 | MRR@5 |
|---|---|---|---|---|
| keyword | 0.61 | 0.69 | 0.72 | 0.654 |
| semantic | 0.64 | 0.83 | 0.89 | 0.739 |
| hybrid | 0.69 | 0.81 | 0.83 | 0.751 |

## exact queries (query shares key terms with the answer)

| mode | Hit@1 | Hit@3 | Hit@5 | MRR@5 |
|---|---|---|---|---|
| keyword | 1.00 | 1.00 | 1.00 | 1.000 |
| semantic | 0.92 | 1.00 | 1.00 | 0.958 |
| hybrid | 1.00 | 1.00 | 1.00 | 1.000 |

## paraphrase queries (different vocabulary, same meaning)

| mode | Hit@1 | Hit@3 | Hit@5 | MRR@5 |
|---|---|---|---|---|
| keyword | 0.33 | 0.50 | 0.58 | 0.419 |
| semantic | 0.42 | 0.83 | 0.92 | 0.614 |
| hybrid | 0.50 | 0.75 | 0.83 | 0.628 |

## typo queries (misspelled or inflected words)

| mode | Hit@1 | Hit@3 | Hit@5 | MRR@5 |
|---|---|---|---|---|
| keyword | 0.50 | 0.58 | 0.58 | 0.542 |
| semantic | 0.58 | 0.67 | 0.75 | 0.646 |
| hybrid | 0.58 | 0.67 | 0.67 | 0.625 |

Mean query latency: keyword 0.05 ms, semantic 7.58 ms, hybrid 7.75 ms.

## How to read this

- This run uses a real local semantic model (BAAI/bge-small-en-v1.5 via fastembed). The offline `hashing` baseline that CI runs is in `docs/retrieval-eval.md`.
- The query set is small and written by the project author. Treat it as a regression test for retrieval quality, not as a general benchmark.
