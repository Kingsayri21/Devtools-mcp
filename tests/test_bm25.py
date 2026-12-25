from devtools_mcp.rag.bm25 import BM25Index, tokenize
from devtools_mcp.rag.chunker import chunk_text
from devtools_mcp.rag.index import DocsIndex

DOC = """# Install
Run pip install to install the package.

## Authentication
Tokens are JWTs signed with HS256. Rotate the signing secret regularly.

## Deployment
Deploy the container to Cloud Run with min instances zero.
"""


def test_chunker_keeps_headings():
    chunks = chunk_text(DOC, "guide.md", max_chars=200)
    assert [c.heading for c in chunks][:3] == ["Install", "Authentication", "Deployment"]


def test_chunker_splits_long_lines():
    chunks = chunk_text("x" * 5000, "a.txt", max_chars=1000)
    assert len(chunks) == 5 and all(len(c.text) <= 1000 for c in chunks)


def test_bm25_ranks_relevant_doc_first():
    docs = [
        tokenize(t)
        for t in ("cloud run deploy container", "jwt token signing secret", "pip install")
    ]
    idx = BM25Index(docs)
    assert idx.search(tokenize("how to sign a jwt token"), 3)[0][0] == 1
    assert idx.search(tokenize("zzzz"), 3) == []


def test_docs_index_search_and_refresh(tmp_path):
    (tmp_path / "guide.md").write_text(DOC)
    (tmp_path / ".env").write_text("SECRET=1")
    idx = DocsIndex(tmp_path)
    hits = idx.search("rotate signing secret", top_k=2)
    assert hits[0]["heading"] == "Authentication" and hits[0]["source"] == "guide.md"
    assert idx.list_sources() == ["guide.md"]
