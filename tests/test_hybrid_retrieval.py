import math
import threading

import pytest

from devtools_mcp.errors import InvalidInputError
from devtools_mcp.rag.embeddings import HashingEmbedder, make_embedder
from devtools_mcp.rag.fusion import reciprocal_rank_fusion
from devtools_mcp.rag.index import DocsIndex
from devtools_mcp.rag.vector import VectorIndex, to_vector

AUTH = """# Authentication
## Token expiry and refresh
Access tokens last 60 minutes. Exchange the refresh token before expiry.
## Revoking access
Administrators can revoke any credential immediately.
"""
BILLING = """# Billing
## Refund policy
Annual plans can be refunded in full within 30 days.
## Failed payments
A declined card is retried after three days.
"""


def cosine(a, b):
    return sum(x * y for x, y in zip(a, b, strict=True))


class CountingEmbedder(HashingEmbedder):
    def __init__(self):
        super().__init__()
        self.docs_embedded = 0

    def embed_documents(self, texts):
        self.docs_embedded += len(texts)
        return super().embed_documents(texts)


def test_rrf_rewards_agreement_and_keeps_single_list_hits():
    fused = reciprocal_rank_fusion([[1, 2], [1, 3]])
    assert [doc for doc, _ in fused] == [1, 2, 3]
    assert fused[0][1] > fused[1][1]


def test_hashing_embedder_is_deterministic_and_normalized():
    a, b = HashingEmbedder(), HashingEmbedder()
    v1, v2 = a.embed_query("rotate the signing secret"), b.embed_query("rotate the signing secret")
    assert v1 == v2
    assert math.isclose(math.sqrt(sum(x * x for x in v1)), 1.0, rel_tol=1e-6)
    assert a.embed_query("the and of") == [0.0] * a.dim  # only stop words: empty vector, no crash


def test_hashing_embedder_tolerates_typos_better_than_unrelated_text():
    e = HashingEmbedder()
    q = e.embed_query("authentication token expiry")
    typo = e.embed_query("authentification tokan expiery")
    unrelated = e.embed_query("refund policy for annual plans")
    assert cosine(q, typo) > cosine(q, unrelated) + 0.2


def test_vector_index_orders_by_similarity_and_applies_threshold():
    idx = VectorIndex([to_vector([1.0, 0.0]), to_vector([0.0, 1.0]), to_vector([0.7, 0.7])])
    hits = idx.search([1.0, 0.0], top_k=3, min_similarity=0.1)
    assert [i for i, _ in hits] == [0, 2]
    with pytest.raises(ValueError):
        idx.search([1.0, 0.0, 0.0], top_k=1)


def test_modes_and_rank_explanations(tmp_path):
    (tmp_path / "auth.md").write_text(AUTH)
    (tmp_path / "billing.md").write_text(BILLING)
    idx = DocsIndex(tmp_path)

    hybrid = idx.search("refresh token expiry", top_k=2, mode="hybrid")
    assert hybrid[0]["heading"] == "Token expiry and refresh"
    assert hybrid[0]["bm25_rank"] == 1 and hybrid[0]["vector_rank"] is not None

    assert idx.search("refresh token expiry", mode="keyword")[0]["vector_rank"] is None
    assert idx.search("refresh token expiry", mode="semantic")[0]["bm25_rank"] is None


def test_semantic_mode_finds_typos_that_keyword_mode_misses(tmp_path):
    (tmp_path / "auth.md").write_text(AUTH)
    (tmp_path / "billing.md").write_text(BILLING)
    idx = DocsIndex(tmp_path)
    assert idx.search("expiery", mode="keyword") == []
    assert idx.search("expiery", mode="semantic")[0]["heading"] == "Token expiry and refresh"


def test_invalid_inputs_rejected(tmp_path):
    (tmp_path / "a.md").write_text(AUTH)
    idx = DocsIndex(tmp_path)
    for bad_mode in ("fuzzy", ""):
        with pytest.raises(InvalidInputError):
            idx.search("tokens", mode=bad_mode)
    for bad_query in ("   ", "x" * 301):
        with pytest.raises(InvalidInputError):
            idx.search(bad_query)


def test_embedding_cache_only_embeds_changed_chunks(tmp_path):
    (tmp_path / "auth.md").write_text(AUTH)
    (tmp_path / "billing.md").write_text(BILLING)
    emb = CountingEmbedder()
    idx = DocsIndex(tmp_path, embedder=emb)
    idx.refresh()
    first = emb.docs_embedded
    assert first >= 4

    idx.refresh(force=True)  # nothing changed: everything comes from the cache
    assert emb.docs_embedded == first

    (tmp_path / "billing.md").write_text(BILLING + "## Usage metering\nOverage is billed hourly.\n")
    idx.refresh(force=True)
    assert 0 < emb.docs_embedded - first < first  # only new/changed chunks were embedded


def test_chunk_cap_marks_index_truncated(tmp_path):
    (tmp_path / "many.md").write_text("".join(f"## Section {i}\ntext {i}\n" for i in range(10)))
    idx = DocsIndex(tmp_path, max_chunks=3)
    idx.refresh()
    assert idx.truncated is True
    assert len(idx.search("section", top_k=20, mode="keyword")) <= 3


def test_concurrent_searches_and_rebuilds_are_safe(tmp_path):
    (tmp_path / "auth.md").write_text(AUTH)
    idx = DocsIndex(tmp_path)
    errors: list[Exception] = []

    def worker():
        try:
            for _ in range(30):
                idx.refresh(force=True)
                assert idx.search("refresh token")
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []


def test_make_embedder_factory():
    assert make_embedder("hashing", "ignored").name == "hashing"
    with pytest.raises(Exception, match="Unknown embedder"):
        make_embedder("nope", "x")
