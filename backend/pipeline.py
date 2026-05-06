"""
Full Cohere RAG pipeline:
  1. Ingest   — chunk the document text
  2. Embed    — embed chunks with embed-english-v3.0 (input_type="search_document")
  3. Retrieve — FAISS cosine-similarity search for top-10 candidates
  4. Rerank   — pass candidates through rerank-english-v3.0, keep top-3
  5. Generate — grounded generation via command-r-plus with documents parameter

State is kept in module-level variables (in-memory, single document at a time).
"""

import os
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cohere
import faiss
import numpy as np
from dotenv import load_dotenv

from chunker import chunk_text, chunk_pages

# ---------------------------------------------------------------------------
# Load .env from the backend directory explicitly, regardless of cwd
# ---------------------------------------------------------------------------

_env_path = Path(__file__).parent / ".env"
load_dotenv(dotenv_path=_env_path, override=True)

# ---------------------------------------------------------------------------
# Cohere client
# ---------------------------------------------------------------------------

_api_key = os.environ.get("COHERE_API_KEY", "")
if not _api_key:
    raise EnvironmentError(
        f"COHERE_API_KEY not found. Make sure it is set in {_env_path}"
    )

co = cohere.Client(api_key=_api_key)

# ---------------------------------------------------------------------------
# In-memory state (one document at a time)
# ---------------------------------------------------------------------------

_chunks: List[Dict[str, Any]] = []
_index: Optional[faiss.IndexFlatIP] = None  # cosine sim via inner-product on normalised vecs
_DATA_DIR = Path(__file__).parent / "data"


def _try_load() -> None:
    """Load index and chunks from disk if they exist."""
    index_path = _DATA_DIR / "index.faiss"
    chunks_path = _DATA_DIR / "chunks.json"
    if index_path.exists() and chunks_path.exists():
        global _index, _chunks
        _index = faiss.read_index(str(index_path))
        with open(chunks_path, "r", encoding="utf-8") as f:
            _chunks = json.load(f)
        print(f"Loaded index and {len(_chunks)} chunks from {_DATA_DIR}")


def _save() -> None:
    """Save index and chunks to disk."""
    _DATA_DIR.mkdir(parents=True, exist_ok=True)
    if _index is not None:
        faiss.write_index(_index, str(_DATA_DIR / "index.faiss"))
    with open(_DATA_DIR / "chunks.json", "w", encoding="utf-8") as f:
        json.dump(_chunks, f, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def ingest_document(passages: List[Tuple[str, Optional[int]]]) -> int:
    """
    Chunk passages (text, page_number_or_None), embed each chunk, and build a FAISS index.
    Returns the number of chunks created.
    """
    global _chunks, _index

    chunks = chunk_pages(passages)
    if not chunks:
        raise ValueError("No text chunks could be extracted from the document.")

    # Extract text for embedding
    texts = [c["text"] for c in chunks]
    embeddings = _embed(texts, input_type="search_document")  # (N, D) float32

    # Build FAISS index using inner-product on L2-normalised vectors
    # → equivalent to cosine similarity.
    vecs = embeddings.copy()
    faiss.normalize_L2(vecs)
    index = faiss.IndexFlatIP(vecs.shape[1])
    index.add(vecs)

    _chunks = chunks
    _index = index

    _save()

    return len(_chunks)


def query_document(query: str, chat_history: Optional[List[dict]] = None) -> Dict[str, Any]:
    """
    Run the full retrieve → rerank → generate pipeline for *query*.
    Returns a dict with 'answer', 'citations', and 'source_chunks'.
    """
    if _index is None or not _chunks:
        raise RuntimeError("No document has been loaded.")

    # ---- Step 2 (query side): embed the query --------------------------------
    q_emb = _embed([query], input_type="search_query")
    faiss.normalize_L2(q_emb)

    # ---- Step 3: retrieve top-10 by cosine similarity -----------------------
    k = min(10, len(_chunks))
    scores, indices = _index.search(q_emb, k)
    candidate_texts = [_chunks[i]["text"] for i in indices[0]]

    # ---- Step 4: rerank → top-3 ----------------------------------------------
    # This is the key differentiator: raw vector similarity captures semantic
    # closeness but misses fine-grained query-passage relevance.  The cross-
    # encoder reranker reads both the query and each passage together, giving
    # much more accurate relevance scores at the cost of higher latency (which
    # is acceptable here since we only rerank 10 candidates, not the whole corpus).
    rerank_resp = co.rerank(
        model="rerank-english-v3.0",
        query=query,
        documents=candidate_texts,
        top_n=3,
    )

    top_chunks: List[Dict[str, Any]] = []
    for result in rerank_resp.results:
        full_idx = int(indices[0][result.index])
        top_chunks.append(
            {
                "id": f"chunk_{full_idx}",
                "text": candidate_texts[result.index],
                "relevance_score": float(result.relevance_score),
                "pages": _chunks[full_idx].get("pages", []),
            }
        )

    # ---- Step 5: grounded generation ----------------------------------------
    # The `documents` parameter tells command-r-plus to stay grounded in the
    # provided context and emit inline citations back to source chunks.
    documents = [{"id": c["id"], "text": c["text"]} for c in top_chunks]

    chat_resp = co.chat(
        model="command-r-plus-08-2024",
        message=query,
        documents=documents,
        chat_history=chat_history,
    )

    # Serialise citations (character-level positions in response.text)
    citations = []
    if chat_resp.citations:
        for cit in chat_resp.citations:
            citations.append(
                {
                    "start": cit.start,
                    "end": cit.end,
                    "text": cit.text,
                    "document_ids": list(cit.document_ids),
                }
            )

    return {
        "answer": chat_resp.text,
        "citations": citations,
        "source_chunks": top_chunks,
    }


def reset() -> None:
    """Clear the in-memory index and delete persisted data files."""
    global _chunks, _index
    _chunks = []
    _index = None
    
    index_path = _DATA_DIR / "index.faiss"
    chunks_path = _DATA_DIR / "chunks.json"
    if index_path.exists():
        index_path.unlink()
    if chunks_path.exists():
        chunks_path.unlink()


def has_document() -> bool:
    return _index is not None and len(_chunks) > 0


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _embed(texts: List[str], input_type: str) -> np.ndarray:
    """
    Call the Cohere Embed API and return a float32 numpy array of shape (N, D).

    input_type must be "search_document" when embedding corpus chunks and
    "search_query" when embedding the user's question.  Using the wrong type
    degrades retrieval quality because the model was trained with these
    asymmetric prefixes.
    """
    resp = co.embed(
        texts=texts,
        model="embed-english-v3.0",
        input_type=input_type,
        embedding_types=["float"],
    )
    return np.array(resp.embeddings.float, dtype="float32")


# Load persisted state on module import (after all defs/state are declared)
_try_load()
