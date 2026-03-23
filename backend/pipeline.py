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
from pathlib import Path
from typing import Any, Dict, List, Optional

import cohere
import faiss
import numpy as np
from dotenv import load_dotenv

from chunker import chunk_text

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

_chunks: List[str] = []
_index: Optional[faiss.IndexFlatIP] = None  # cosine sim via inner-product on normalised vecs


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def ingest_document(text: str) -> int:
    """
    Chunk *text*, embed each chunk, and build a FAISS index.
    Returns the number of chunks created.
    """
    global _chunks, _index

    chunks = chunk_text(text)
    if not chunks:
        raise ValueError("No text chunks could be extracted from the document.")

    embeddings = _embed(chunks, input_type="search_document")  # (N, D) float32

    # Build FAISS index using inner-product on L2-normalised vectors
    # → equivalent to cosine similarity.
    vecs = embeddings.copy()
    faiss.normalize_L2(vecs)
    index = faiss.IndexFlatIP(vecs.shape[1])
    index.add(vecs)

    _chunks = chunks
    _index = index

    return len(_chunks)


def query_document(query: str) -> Dict[str, Any]:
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
    candidate_texts = [_chunks[i] for i in indices[0]]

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
        top_chunks.append(
            {
                "id": f"chunk_{result.index}",          # stable id for citation linking
                "text": candidate_texts[result.index],
                "relevance_score": float(result.relevance_score),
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
    """Clear the in-memory index so a new document can be uploaded."""
    global _chunks, _index
    _chunks = []
    _index = None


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
