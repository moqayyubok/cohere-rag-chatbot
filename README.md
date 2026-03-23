# Cohere RAG Chatbot

A production-quality Retrieval-Augmented Generation (RAG) chatbot built end-to-end on Cohere's model stack. Upload any PDF or text document and ask questions about it. Every answer is grounded in the document with inline citations showing exactly which passages the model used.

---

## The Five-Step RAG Pipeline

### Step 1 — Document Ingestion

The uploaded document is split into overlapping text chunks using a recursive character splitter (chunk size ≈ 512 tokens / 2 048 characters, overlap ≈ 50 tokens / 200 characters). Splitting is recursive: the splitter first tries to break on paragraph boundaries (`\n\n`), then newlines, then sentence endings, then spaces, and finally individual characters — always using the coarsest separator that produces small-enough chunks.

**Why chunking matters:** Language models have a fixed context window. Chunking lets us index arbitrarily large documents and feed only the most relevant passages to the generation model, keeping latency and cost low while preserving the model's ability to process each passage fully.

**Why overlap?** A 50-token overlap between consecutive chunks ensures that sentences straddling a boundary are not silently split, preventing retrieval misses for queries whose answer lies at a chunk boundary.

---

### Step 2 — Embedding with `embed-english-v3.0`

Each chunk is embedded using Cohere's `embed-english-v3.0` model with `input_type="search_document"`. The resulting vectors are normalised and stored in a FAISS `IndexFlatIP` (inner-product index), which is equivalent to cosine similarity on unit vectors.

When the user sends a question, it is embedded with the same model but `input_type="search_query"`. Using asymmetric input types is critical: `embed-english-v3.0` was trained with separate prefixes for documents and queries, so swapping them degrades retrieval quality measurably.

**Why `embed-english-v3.0`?** It consistently leads or near-leads the [MTEB leaderboard](https://huggingface.co/spaces/mteb/leaderboard) for retrieval tasks. It produces 1 024-dimensional vectors that capture rich semantic meaning — paraphrase matches, concept synonymy, and cross-lingual semantics — far beyond simple keyword overlap.

---

### Step 3 — Vector Retrieval (top-10)

The normalised query vector is compared against all indexed chunk vectors using FAISS inner-product search, returning the 10 most semantically similar chunks. This is a bi-encoder approach: query and document were each encoded independently, so lookup is a single matrix multiply — milliseconds even for millions of chunks.

**Why retrieve 10 before reranking?** The reranker is more accurate but slower (it reads query+passage jointly). Retrieving a wider candidate set gives it more material to work with while keeping the final answer focused on only 3 passages.

---

### Step 4 — Reranking with `rerank-english-v3.0` ⬅ the key step

The 10 retrieved candidates are passed through Cohere's `rerank-english-v3.0` cross-encoder along with the original query. The reranker returns a relevance score for each candidate, and the top 3 are kept.

**Why reranking dramatically improves results over raw vector search:**

Vector embeddings compress a passage into a single fixed-size vector. This compression is lossy — the embedding must capture everything a passage might mean, regardless of what query it will be paired with. As a result, bi-encoder retrieval is good at "broad strokes" semantic similarity but misses subtle differences in relevance.

A cross-encoder (reranker) does *not* encode query and passage separately. It concatenates them and runs a transformer that attends across both simultaneously, computing a relevance score that is sensitive to the specific interaction between the query and the passage. This is the same mechanism that makes reading comprehension models work.

Concretely: imagine a query "What are the side effects of Drug X?" Vector search might return passages about Drug X's mechanism, dosage, efficacy, and clinical trials — all semantically close. The reranker reads each passage *alongside* the question and correctly promotes only the passage that actually discusses side effects. The gain is largest for queries that require specific factual alignment rather than topic proximity.

The trade-off is latency: cross-encoders are O(n) in the number of candidates because each pair requires a forward pass. By applying the reranker to only 10 candidates (not the entire corpus), we get the precision benefit at minimal extra cost.

---

### Step 5 — Grounded Generation with `command-r-plus-08-2024`

The top 3 reranked chunks are passed to `command-r-plus-08-2024` via the `documents` parameter of the Chat API. This activates Cohere's **grounded generation** mode, where the model is instructed to base its answer on the provided documents and emit inline citations pointing back to which document each claim comes from.

The API returns:
- `response.text` — the answer with citations already rendered
- `response.citations` — an array of `{start, end, text, document_ids}` objects giving character-level positions of each cited span, enabling the UI to render clickable inline citation markers

**Why grounded generation matters:** A standard LLM generates from parametric memory and can hallucinate facts. Grounded generation anchors every claim to a retrieved passage — the model can only cite what it actually received. This is verifiable by the user, who can click any citation to see the exact source passage.

---

## Architecture Diagram

```
User query
    │
    ▼
embed-english-v3.0 (input_type="search_query")
    │
    ▼
FAISS cosine search → top-10 chunks
    │
    ▼
rerank-english-v3.0 (cross-encoder) → top-3 chunks
    │
    ▼
command-r-plus  ←  top-3 chunks as `documents`
    │
    ▼
Grounded answer + character-level citations
```

---

## Why Cohere?

| Model | Role | Why this choice |
|---|---|---|
| `embed-english-v3.0` | Chunk & query embedding | State-of-the-art on MTEB retrieval benchmarks. Asymmetric `input_type` parameter is purpose-built for RAG — the model was trained to distinguish between document representation and query representation, which is not a property of generic embedding models. |
| `rerank-english-v3.0` | Candidate reranking | Cohere's reranker is a cross-encoder purpose-built for retrieval augmentation. It outperforms bi-encoder similarity for precision-critical applications and is available as a dedicated API endpoint, so it requires no local GPU or model download. |
| `command-r-plus-08-2024` | Grounded generation | Cohere's flagship instruction-following model, trained specifically for RAG. The `documents` parameter triggers first-party support for grounded generation and inline citations — this is not a prompt trick; it is baked into the model's training. `command-r-plus-08-2024` also supports long context (up to 128K tokens), making it suitable for documents that cannot be fully compressed into a short prompt. |

---

## Project Structure

```
cohere-rag-chatbot/
├── backend/
│   ├── main.py          FastAPI routes (/api/upload, /api/chat, /api/reset)
│   ├── pipeline.py      Full RAG pipeline: embed → FAISS → rerank → generate
│   ├── chunker.py       Recursive character splitter
│   ├── requirements.txt Python dependencies
│   └── .env.example     API key template
├── frontend/
│   ├── src/
│   │   ├── App.tsx               Root component, state management
│   │   ├── api.ts                Typed fetch wrappers for all backend routes
│   │   ├── types.ts              Shared TypeScript interfaces
│   │   └── components/
│   │       ├── ChatWindow.tsx    Scrollable message list + empty states
│   │       ├── MessageBubble.tsx Per-message rendering with inline citations
│   │       ├── FileUpload.tsx    Upload button with drag-and-drop
│   │       └── CitationPanel.tsx Slide-in panel showing source chunk + score
│   ├── index.html
│   ├── vite.config.ts    Proxies /api → localhost:8000
│   └── tailwind.config.js
├── create_demo_pdf.py   Generates demo.pdf (run once)
└── README.md
```

---

## Setup

### Prerequisites

- Python 3.10+
- Node.js 18+
- A Cohere API key — [get one free at cohere.com](https://cohere.com)

### 1. Clone the repo

```bash
git clone https://github.com/moqayyubok/cohere-rag-chatbot
cd cohere-rag-chatbot
```

### 2. Backend

```bash
cd backend

# Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Set your API key
cp .env.example .env
# Open .env and replace "your_cohere_api_key_here" with your actual key

# Start the server
uvicorn main:app --reload --port 8000
```

### 3. Frontend

```bash
# In a separate terminal, from the project root:
cd frontend
npm install
npm run dev
# Opens at http://localhost:5173
```

### 4. Generate the demo PDF (optional)

```bash
# From the project root (with the backend venv active):
pip install fpdf2
python create_demo_pdf.py
# Creates demo.pdf — a multi-topic document about neural networks and deep learning
```

### 5. Test it

1. Open `http://localhost:5173`
2. Click **Upload document** and select `demo.pdf` (or any PDF/TXT file)
3. Wait a moment for chunking + embedding (progress shown in the header)
4. Ask questions like:
   - *"What is backpropagation?"*
   - *"How does the Adam optimiser work?"*
   - *"What is the difference between RNNs and Transformers?"*
   - *"Why is RAG better than relying on parametric knowledge?"*
5. Click any citation marker `[1]` `[2]` `[3]` to see the exact source passage in the panel on the right

---

## API Reference

| Endpoint | Method | Body | Response |
|---|---|---|---|
| `/api/upload` | `POST` | `multipart/form-data` (file) | `{ message, chunk_count, filename }` |
| `/api/chat` | `POST` | `{ "query": "string" }` | `{ answer, citations, source_chunks }` |
| `/api/reset` | `POST` | — | `{ message }` |
| `/api/status` | `GET` | — | `{ document_loaded }` |

### Citation object

```json
{
  "start": 42,
  "end": 97,
  "text": "self-attention allows every position to attend to every other position",
  "document_ids": ["chunk_1"]
}
```

`start` and `end` are character offsets into `answer`. The UI uses these to render highlighted spans with clickable superscript markers.

---

Built by Qayyum Bokhari — [github.com/moqayyubok](https://github.com/moqayyubok)
