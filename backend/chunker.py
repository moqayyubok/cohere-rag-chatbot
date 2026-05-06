"""
Recursive character-based text splitter.
Approximates token-based chunking at ~4 chars per token:
  - chunk_size=2048  chars ≈ 512 tokens
  - chunk_overlap=200 chars ≈ 50 tokens
Splits by progressively finer separators until chunks are small enough.
"""

from typing import Any, Dict, List, Optional, Tuple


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


def chunk_pages(
    passages: List[Tuple[str, Optional[int]]],
    chunk_size: int = CHUNK_SIZE,
    chunk_overlap: int = CHUNK_OVERLAP,
) -> List[Dict[str, Any]]:
    """
    Chunk passages that have (text, page_number) tuples.
    
    Each output dict has:
      - text: the chunk text (str)
      - pages: list of unique sorted page ints, or [] if all-None
    """
    if not passages:
        return []

    # Join all page texts with \n\n separator, build char->page map
    joined_text = []
    char_to_page: List[Optional[int]] = []

    for page_text, page_num in passages:
        for ch in page_text:
            joined_text.append(ch)
            char_to_page.append(page_num)

        joined_text.append("\n")
        char_to_page.append(None)
        joined_text.append("\n")
        char_to_page.append(None)

    joined = "".join(joined_text)

    # Run existing chunk_text logic on joined text
    chunk_texts = _split(
        joined.strip(),
        ["\n\n", "\n", ". ", " ", ""],
        chunk_size,
        chunk_overlap,
    )

    # For each chunk, find char offset and determine pages
    result: List[Dict[str, Any]] = []
    last_end = 0

    for chunk_text in chunk_texts:
        start = joined.find(chunk_text, last_end)
        if start == -1:
            start = last_end
        end = start + len(chunk_text)

        # Collect pages from char range [start, end)
        pages: List[Optional[int]] = char_to_page[start:end]
        unique_pages = sorted(set(p for p in pages if p is not None))
        page_list = [] if not unique_pages else unique_pages

        result.append({"text": chunk_text, "pages": page_list})
        last_end = end

    return result
