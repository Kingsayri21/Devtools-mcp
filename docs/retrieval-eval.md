# Retrieval evaluation (hashing)

36 labeled queries over a 10-document, 40-section corpus (`evals/retrieval/`). A hit means the labeled section is within the top 5 results.
Index build (chunk + BM25 + embed): 10 ms.

## Overall

| mode | Hit@1 | Hit@3 | Hit@5 | MRR@5 |
|---|---|---|---|---|
| keyword | 0.61 | 0.69 | 0.72 | 0.654 |
| semantic | 0.56 | 0.67 | 0.75 | 0.627 |
| hybrid | 0.64 | 0.72 | 0.81 | 0.692 |

## exact queries (query shares key terms with the answer)

| mode | Hit@1 | Hit@3 | Hit@5 | MRR@5 |
|---|---|---|---|---|
| keyword | 1.00 | 1.00 | 1.00 | 1.000 |
| semantic | 1.00 | 1.00 | 1.00 | 1.000 |
| hybrid | 1.00 | 1.00 | 1.00 | 1.000 |

## paraphrase queries (different vocabulary, same meaning)

| mode | Hit@1 | Hit@3 | Hit@5 | MRR@5 |
|---|---|---|---|---|
| keyword | 0.33 | 0.50 | 0.58 | 0.419 |
| semantic | 0.00 | 0.25 | 0.42 | 0.153 |
| hybrid | 0.33 | 0.50 | 0.58 | 0.410 |

## typo queries (misspelled or inflected words)

| mode | Hit@1 | Hit@3 | Hit@5 | MRR@5 |
|---|---|---|---|---|
| keyword | 0.50 | 0.58 | 0.58 | 0.542 |
| semantic | 0.67 | 0.75 | 0.83 | 0.729 |
| hybrid | 0.58 | 0.67 | 0.83 | 0.667 |

Mean query latency: keyword 0.02 ms, semantic 0.78 ms, hybrid 0.81 ms.

## How to read this

- The default `hashing` embedder is lexical (word, bigram and character n-gram features). It helps with typos and word forms but cannot match true synonyms, so the paraphrase rows show little gain. Run with `--embedder fastembed` to measure a real semantic model.
- The query set is small and written by the project author. Treat it as a regression test for retrieval quality, not as a general benchmark.
