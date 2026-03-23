"""
Recursive character-based text splitter.
Approximates token-based chunking at ~4 chars per token:
  - chunk_size=2048  chars ≈ 512 tokens
  - chunk_overlap=200 chars ≈ 50 tokens
Splits by progressively finer separators until chunks are small enough.
"""

from typing import List


CHUNK_SIZE = 2048    # ≈ 512 tokens @ 4 chars/token
CHUNK_OVERLAP = 200  # ≈ 50  tokens @ 4 chars/token


def chunk_text(
    text: str,
    chunk_size: int = CHUNK_SIZE,
    chunk_overlap: int = CHUNK_OVERLAP,
) -> List[str]:
    """
    Split *text* into overlapping chunks using a recursive strategy.

    The splitter tries separators in order — paragraphs, newlines, sentences,
    words, characters — moving to a finer one only when a fragment is still
    larger than *chunk_size*.  Consecutive small fragments are merged up to
    *chunk_size*, and the tail of each chunk is carried into the next as the
    overlap window.
    """
    cleaned = text.strip()
    if not cleaned:
        return []
    separators = ["\n\n", "\n", ". ", " ", ""]
    return _split(cleaned, separators, chunk_size, chunk_overlap)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _split(
    text: str,
    separators: List[str],
    chunk_size: int,
    chunk_overlap: int,
) -> List[str]:
    """Recursively split *text* with the first matching separator."""
    if len(text) <= chunk_size:
        return [text]

    # Choose the coarsest separator that actually appears in the text.
    sep = ""
    remaining = []
    for i, candidate in enumerate(separators):
        if candidate == "" or candidate in text:
            sep = candidate
            remaining = separators[i + 1 :]
            break

    fragments = text.split(sep) if sep else list(text)

    chunks: List[str] = []
    bucket: List[str] = []      # fragments accumulated for the current chunk
    bucket_len: int = 0

    def _flush_bucket() -> None:
        """Join bucket into a chunk, recurse if still too large."""
        merged = sep.join(bucket)
        if len(merged) > chunk_size and remaining:
            chunks.extend(_split(merged, remaining, chunk_size, chunk_overlap))
        elif merged:
            chunks.append(merged)

    def _build_overlap() -> tuple[List[str], int]:
        """Return the trailing overlap window of the current bucket."""
        window: List[str] = []
        length = 0
        for frag in reversed(bucket):
            added = len(frag) + (len(sep) if window else 0)
            if length + added > chunk_overlap:
                break
            window.insert(0, frag)
            length += added
        return window, length

    for frag in fragments:
        frag_contribution = len(frag) + (len(sep) if bucket else 0)

        # Fragment alone is bigger than chunk_size — recurse immediately.
        if len(frag) > chunk_size and remaining:
            if bucket:
                _flush_bucket()
                bucket, bucket_len = _build_overlap()
            chunks.extend(_split(frag, remaining, chunk_size, chunk_overlap))
            continue

        # Adding this fragment would overflow the current bucket — flush first.
        if bucket and bucket_len + frag_contribution > chunk_size:
            _flush_bucket()
            bucket, bucket_len = _build_overlap()

        bucket.append(frag)
        bucket_len += frag_contribution

    if bucket:
        _flush_bucket()

    return [c.strip() for c in chunks if c.strip()]
