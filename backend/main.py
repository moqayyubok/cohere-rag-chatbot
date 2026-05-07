"""
FastAPI application — routes for document upload, chat, and reset.
"""

import io
import os
from typing import List, Optional, Tuple

import pdfplumber
from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pdfminer.pdfparser import PDFSyntaxError
from pydantic import BaseModel

load_dotenv()

import pipeline  # noqa: E402 — must come after load_dotenv so env vars are present

# ---------------------------------------------------------------------------
# App setup
# ---------------------------------------------------------------------------

app = FastAPI(title="Cohere RAG Chatbot API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",  # Vite default
        "http://localhost:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Request / response models
# ---------------------------------------------------------------------------


class ChatRequest(BaseModel):
    query: str
    chat_history: Optional[List[dict]] = None


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@app.post("/api/upload")
async def upload_document(file: UploadFile = File(...)):
    """
    Accept a PDF or plain-text file, extract its text, chunk it, embed the
    chunks, and store a FAISS index in memory.
    """
    content = await file.read()
    filename = file.filename or ""

    is_pdf = filename.lower().endswith(".pdf")
    if is_pdf:
        try:
            passages = _extract_pdf(content)
        except (getattr(pdfplumber, "PDFSyntaxError", PDFSyntaxError), PDFSyntaxError) as exc:
            raise HTTPException(
                status_code=400,
                detail="PDF could not be read. It may be password-protected or corrupted.",
            ) from exc
        except Exception as exc:
            raise HTTPException(
                status_code=400,
                detail="PDF could not be read. It may be password-protected or corrupted.",
            ) from exc
    elif filename.lower().endswith(".txt") or (file.content_type or "").startswith("text/"):
        text = content.decode("utf-8", errors="ignore")
        passages = [(text, None)]
    else:
        raise HTTPException(
            status_code=400,
            detail="Unsupported file type. Please upload a PDF (.pdf) or plain-text (.txt) file.",
        )

    text = "\n\n".join([p[0] for p in passages])
    if not text.strip():
        if is_pdf:
            raise HTTPException(
                status_code=400,
                detail="No text found. This appears to be a scanned/image-only PDF — OCR is not yet supported. Try a text-based PDF or paste the text into a .txt file.",
            )
        raise HTTPException(
            status_code=400,
            detail="No text found in the .txt file. Please upload a non-empty text file.",
        )

    try:
        chunk_count = pipeline.ingest_document(passages)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Processing failed: {exc}") from exc

    return {
        "message": f"Document ingested successfully.",
        "chunk_count": chunk_count,
        "filename": filename,
    }


@app.post("/api/chat")
async def chat(request: ChatRequest):
    """
    Run the full RAG pipeline (embed query → FAISS retrieve → Cohere rerank →
    command-r-plus grounded generation) and return the answer with citations.
    """
    query = request.query.strip()
    if not query:
        raise HTTPException(status_code=400, detail="Query cannot be empty.")

    if not pipeline.has_document():
        return {
            "answer": "Please upload a document first before asking questions.",
            "citations": [],
            "source_chunks": [],
        }

    try:
        result = pipeline.query_document(query, chat_history=request.chat_history)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Query failed: {exc}") from exc

    return result


@app.post("/api/reset")
async def reset():
    """Clear the current document and index so a new one can be uploaded."""
    pipeline.reset()
    return {"message": "Document cleared. You may upload a new document."}


@app.get("/api/status")
async def status():
    return {"document_loaded": pipeline.has_document()}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _extract_pdf(content: bytes) -> List[Tuple[str, int]]:
    pages = []
    with pdfplumber.open(io.BytesIO(content)) as pdf:
        for page_num, page in enumerate(pdf.pages, start=1):
            page_text = page.extract_text()
            if page_text:
                pages.append((page_text, page_num))
    return pages
