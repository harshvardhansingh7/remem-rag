# Nexus AI — RAG + remem-ai Reference Implementation

A complete, production-oriented Retrieval-Augmented Generation (RAG) pipeline integrated with **[remem-ai](https://github.com/harshvardhansingh7/unuseful)** as a semantic cache layer. This project demonstrates how to eliminate redundant vector database searches and LLM calls by intelligently reusing previous AI work — without changing your embedding model, vector database, or LLM.

---

## Table of Contents

- [Project Overview](#project-overview)
- [Features](#features)
- [Architecture](#architecture)
- [Runtime Flow](#runtime-flow)
- [Project Structure](#project-structure)
- [Embedding Model](#embedding-model)
- [Vector Database](#vector-database)
- [remem-ai Integration](#remem-ai-integration)
- [API Documentation](#api-documentation)
- [Installation](#installation)
- [Running the Project](#running-the-project)
- [Example Queries](#example-queries)
- [Metrics](#metrics)
- [Future Improvements](#future-improvements)

---

## Project Overview

Most RAG systems process every query independently. A user asking *"What is JWT?"* followed by *"Explain JWT authentication"* triggers two separate vector searches, two LLM calls, and generates nearly identical responses. This is wasteful.

**Nexus AI** solves this with remem-ai, a semantic work-reuse engine that sits in front of the RAG pipeline. Before touching the vector database or calling the LLM, remem-ai compares the current query embedding against previously processed queries. If the queries are semantically close enough, it returns the cached result — saving the expensive work downstream.

This repository is a self-contained reference implementation that shows exactly how to wire remem-ai into a real RAG pipeline. It includes:

- A **baseline RAG backend** (`backend.py`) — keyword-based retrieval, no embeddings, original system untouched
- An **upgraded RAG + remem-ai backend** (`backend_remem.py`) — proper semantic embeddings (fastembed), FAISS vector store, and remem-ai semantic cache

The knowledge base covers backend engineering topics: Spring Boot, JWT authentication, Redis caching, Apache Kafka, and RAG architecture itself.

---

## Features

| Feature | Baseline RAG | RAG + remem-ai |
|---|---|---|
| Document ingestion | Yes | Yes |
| Document chunking (500 chars, 100 overlap) | Yes | Yes |
| Keyword-based retrieval | Yes | — |
| Semantic embeddings (bge-small-en-v1.5) | — | Yes |
| FAISS vector database | — | Yes |
| Persisted FAISS index | — | Yes |
| LLM generation (Groq API) | Yes | Yes |
| remem-ai semantic cache | — | Yes |
| Response Reuse (skip DB + LLM) | — | Yes |
| Retrieval Reuse (skip DB only) | — | Yes |
| Cache Miss (full pipeline) | — | Yes |
| Metrics API | — | Yes |
| Persistent remem cache (JSON) | — | Yes |
| Chat frontend | Yes | Yes |

---

## Architecture

### Normal RAG Architecture

**Application Startup**

```text
Application Startup
        │
        ▼
Load Documents
        │
        ▼
Chunk Documents
        │
        ▼
Generate Document Embeddings
        │
        ▼
Store in FAISS
        │
        ▼
Ready
```

**Runtime**

```text
User Query
      │
      ▼
Generate Query Embedding
      │
      ▼
FAISS Search
      │
      ▼
Retrieved Context
      │
      ▼
Prompt + Context
      │
      ▼
LLM
      │
      ▼
Response
```

---

### RAG + remem-ai Architecture

**Runtime**

```text
User Query
      │
      ▼
Generate Query Embedding
      │
      ▼
remem-ai
      │
 ┌────┼──────────────┐
 │    │              │
 │    │              │
 ▼    ▼              ▼
Response        Retrieval      MISS
Reuse           Reuse
 │               │              │
 │               │              ▼
 │               │         FAISS Search
 │               │              │
 │               ▼              ▼
 │        Cached Context   Retrieved Context
 │               │              │
 │               └──────┬───────┘
 │                      ▼
 │               Prompt + Context
 │                      ▼
 │                     LLM
 │                      ▼
 └──────────────► Final Response
```

- **Response Reuse** — skips both FAISS and the LLM; the cached response is returned directly.
- **Retrieval Reuse** — skips FAISS only; the LLM is called with the cached context and the new question.
- **MISS** — executes the complete RAG pipeline and stores the result in remem-ai.

### Component Descriptions

**Document Loader** (`rag/document_loader.py`)
Reads `data/knowledge.txt` and splits it into overlapping chunks of 500 characters with a 100-character overlap. Each chunk becomes a searchable document in the vector store.

**Embedder** (`rag/embedder.py`)
The single embedding pipeline for the entire project. Uses `BAAI/bge-small-en-v1.5` via `fastembed` to produce 384-dimensional float vectors. Designed as a swappable module — changing only this file changes the embedding model everywhere.

**FAISS Vector Store** (`rag/vector_store_faiss.py`)
Stores document embeddings in a FAISS `IndexFlatIP` index with L2-normalized vectors, which computes cosine similarity. Persists to disk after the first build. Loads from disk on subsequent starts.

**remem-ai Client** (inside `rag/rag_pipeline_remem.py`)
Semantic cache engine. Receives the query embedding, compares it against stored embeddings, and returns one of three decisions: `RESPONSE_REUSED`, `RETRIEVAL_REUSED`, or `MISS`. Persists to `remem_store.json`.

**FastAPI Backend** (`backend_remem.py`)
HTTP server on port 8002. Handles startup (FAISS initialization), POST `/ask`, GET `/metrics`, and GET `/`. Routes requests to `RAGPipelineWithRemem`.

**LLM** (Groq API, model: `openai/gpt-oss-20b`)
Generates the final response given a question and retrieved context. Only called on `MISS` and `RETRIEVAL_REUSED` decisions — never on `RESPONSE_REUSED`.

**Frontend** (`frontend/`)
Vanilla JavaScript chat UI. `index.html` + `script.js` call port 8000 (baseline). `index_remem.html` + `script_remem.js` call port 8002 (remem-enabled).

---

## Runtime Flow

### Startup

```
Application start
       │
       ▼
Load .env (GROQ_API_KEY)
       │
       ▼
DocumentLoader reads data/knowledge.txt
Splits into ~500-char chunks
       │
       ▼
Does faiss_index/index.faiss exist?
       │
      YES ──────────────────────────────► Load persisted index from disk
       │                                  (fast, ~milliseconds)
      NO
       │
       ▼
Embed all document chunks
(one batch call — runs once only)
       │
       ▼
Build FAISS IndexFlatIP
Normalize vectors → cosine similarity
Save to faiss_index/
       │
       ▼
Initialize remem-ai Client
Load remem_store.json (if exists)
       │
       ▼
Server ready — listening on port 8002
```

### Query Flow

Every incoming query follows this path:

```
POST /ask { "question": "..." }
       │
       ▼
embed(question)          ← ONE embedding call, result reused everywhere
       │
       ▼
remem.check(embedding)
       │
       ├──── RESPONSE_REUSED (similarity ≥ 0.95) ────────────────────┐
       │                                                              │
       ├──── RETRIEVAL_REUSED (0.80 ≤ similarity < 0.95) ───────┐    │
       │                                                          │    │
       └──── MISS (similarity < 0.80) ──────────────────┐        │    │
                                                         │        │    │
                                                         ▼        │    │
                                                 FAISS.search()   │    │
                                                 (same embedding) │    │
                                                         │        │    │
                                                         ▼        ▼    │
                                                       LLM call        │
                                                         │        │    │
                                                         ▼        │    │
                                                 remem.remember() │    │
                                                 (MISS only)      │    │
                                                         │        │    │
                                                         └────────┘    │
                                                                  │    │
                                                                  ▼    ▼
                                                           Return response
                                                    { answer, cache_status,
                                                      similarity_score, reason }
```

### Response Reuse (similarity ≥ 0.95)

The current query is semantically near-identical to a previously answered query.

- Vector database: **skipped**
- LLM: **skipped**
- Returns the stored response directly
- `cache_status: "RESPONSE_HIT"`

Example: *"What is JWT?"* followed by *"What is JWT?"* or *"Tell me about JWT"*

### Retrieval Reuse (0.80 ≤ similarity < 0.95)

The current query is related to a previously answered query, close enough that the stored context (retrieved documents) is still relevant — but the question is different enough that a fresh LLM answer is appropriate.

- Vector database: **skipped** (stored context is reused)
- LLM: **called** with the stored context and the new question
- Response is **not stored** — the original cache entry remains unchanged
- `cache_status: "RETRIEVAL_HIT"`

Example: *"Explain RAG architecture"* followed by *"Explain RAG architecture in detail"* (similarity 0.86)

### Cache Miss (similarity < 0.80)

No sufficiently similar query exists in the cache.

- Vector database: **called** using the same embedding already computed
- LLM: **called** with the newly retrieved context
- Response and context **stored** in remem-ai for future reuse
- `cache_status: "MISS"`

---

## Project Structure

```
rag-ai-agent-main/
│
├── backend.py                   # Baseline RAG — keyword retrieval, port 8000
├── backend_remem.py             # RAG + remem-ai — FAISS + semantic cache, port 8002
│
├── rag/
│   ├── __init__.py
│   ├── document_loader.py       # Reads and chunks knowledge.txt
│   ├── vector_store.py          # Keyword-based retriever (baseline only)
│   ├── rag_pipeline.py          # Baseline pipeline (unchanged)
│   ├── embedder.py              # Single embedding module (fastembed, bge-small)
│   ├── vector_store_faiss.py    # FAISS store — build, search, persist, load
│   └── rag_pipeline_remem.py   # Full pipeline with remem-ai integration
│
├── frontend/
│   ├── index.html               # Chat UI for baseline RAG (port 8000)
│   ├── script.js                # Calls http://127.0.0.1:8000/ask
│   ├── index_remem.html         # Chat UI for RAG + remem-ai (port 8002)
│   ├── script_remem.js          # Calls http://127.0.0.1:8002/ask
│   └── style.css                # Shared stylesheet
│
├── data/
│   └── knowledge.txt            # Knowledge base (Spring Boot, JWT, Redis, Kafka, RAG)
│
├── faiss_index/                 # Auto-created on first run
│   ├── index.faiss              # Persisted FAISS index (binary)
│   └── docs.npy                 # Document text array
│
├── remem_store.json             # Persisted remem-ai cache (auto-created)
│
├── requirements.txt
├── Dockerfile
└── .env                         # GROQ_API_KEY=your_key_here
```

---

## Embedding Model

### Model: `BAAI/bge-small-en-v1.5`

| Property | Value |
|---|---|
| Provider | BAAI (Beijing Academy of AI) |
| Dimensions | 384 |
| Runtime | ONNX via `fastembed` |
| Download size | ~130 MB (first run only) |
| PyTorch required | No |
| Similarity metric | Cosine |

### Why This Model

`bge-small-en-v1.5` was selected because:

1. **No PyTorch dependency.** `fastembed` runs ONNX models directly, which keeps the install fast and the dependency surface small.
2. **Strong semantic similarity.** Near-paraphrase pairs score above 0.95 (ideal for Response Reuse), while related-but-distinct pairs land in the 0.80–0.94 range (ideal for Retrieval Reuse). Completely different topics score below 0.80.
3. **Small but capable.** At 384 dimensions, it is fast enough for real-time requests while producing meaningfully better similarity scores than hash-based approaches.

### How Embeddings Are Generated

**Document embeddings** — computed once at startup via `embed_batch()`. All document chunks are embedded in a single batch call, normalized, and stored in FAISS.

**Query embeddings** — computed once per request via `embed()`. The returned vector is passed to both remem-ai's `check()` and FAISS's `search()`. There is exactly one `embed()` call per request.

```python
# rag/embedder.py — the entire embedding surface area

def embed(text: str) -> list:
    """Returns a 384-dimensional float list for one query."""

def embed_batch(texts: list) -> np.ndarray:
    """Returns a (n, 384) float32 array for document indexing."""
```

### One Embedding, Two Consumers

A key design constraint: **the query is embedded exactly once**. The same `list[float]` returned by `embed(question)` is passed directly to `remem.check(embedding)` and later to `store.search(embedding, k=5)` on a cache miss. This avoids a second embedding call and guarantees both systems compare against the same vector.

```
question ──► embed() ──► embedding
                              │
                    ┌─────────┴──────────┐
                    ▼                    ▼
             remem.check()         store.search()
             (semantic cache)      (FAISS, if MISS)
```

---

## Vector Database

### Why FAISS

Facebook's FAISS (`faiss-cpu`) was chosen because:

- **No server required.** Runs in-process as a Python library.
- **Fast exact search.** `IndexFlatIP` performs brute-force cosine similarity on the full index in microseconds for knowledge bases of this size.
- **Simple persistence.** A single `faiss.write_index()` call saves the binary index; `faiss.read_index()` loads it.

### How Indexing Works

1. `DocumentLoader` reads and chunks `knowledge.txt`
2. `embed_batch()` embeds all chunks into a `(n, 384)` float32 matrix
3. Vectors are L2-normalized so inner product equals cosine similarity
4. An `IndexFlatIP` index is created with `dim=384`
5. Normalized vectors are added to the index
6. The index is saved to `faiss_index/index.faiss` and the document texts to `faiss_index/docs.npy`

### How Persistence Works

On every subsequent start, the server detects that `faiss_index/index.faiss` exists and loads from disk instead of re-embedding all documents. This makes restarts near-instant. The embedding model is only loaded if a query arrives — it is not used during loading.

```python
if os.path.exists("faiss_index/index.faiss"):
    store = FAISSStore.load("faiss_index")       # instant
else:
    store = FAISSStore.build(docs, embed_batch, dir_path="faiss_index")  # one-time
```

---

## remem-ai Integration

### What Is remem-ai

remem-ai is a semantic work-reuse engine. It stores the embedding, retrieved context, and generated response for every answered query. On subsequent queries, it computes the similarity between the new embedding and all stored embeddings, then decides whether to reuse previous work.

Think of it like a smart cache: instead of caching based on an exact key match (like Redis), remem-ai caches based on *semantic meaning*, so paraphrases and near-equivalent questions benefit from cached results.

### Why It Sits Before the Vector Database

The entire point of remem-ai is to avoid unnecessary work. Vector database search and LLM inference are the two most expensive operations in a RAG pipeline. remem-ai short-circuits both before they happen:

```
Query → embed → remem.check() → decision
                                    │
                    ┌───────────────┼───────────────────┐
                    │               │                   │
              RESPONSE_REUSED  RETRIEVAL_REUSED        MISS
                    │               │                   │
                 Return          Call LLM           Call FAISS
              cached answer   with cached         → Call LLM
              immediately      context            → Store result
```

If remem-ai were placed after the vector database, it would be too late — the expensive search would have already happened.

### Response Reuse

Triggered when `similarity_score ≥ 0.95`.

The current query is so close to a previously answered query that the original response is returned unchanged. Neither the vector database nor the LLM is called.

```
Stored: "What is JWT?"           → answer A
Query:  "What is JWT?"           → similarity 1.00 → return answer A
Query:  "Tell me about JWT"      → similarity 0.97 → return answer A
```

### Retrieval Reuse

Triggered when `0.80 ≤ similarity_score < 0.95`.

The current query is related to a stored query — close enough that the previously retrieved context is still relevant. The vector database search is skipped, and the stored context is passed to the LLM with the new question to generate a fresh answer.

```
Stored: "Explain RAG architecture"    → context C
Query:  "Explain RAG architecture in detail"
        similarity = 0.86 → skip FAISS, call LLM(new_question, context C)
```

### What Is Stored Inside remem-ai

When a `MISS` occurs, remem-ai stores three things:

| Stored | Contents |
|---|---|
| `embedding` | The 384-dimensional query vector |
| `result` | The LLM-generated answer (string) |
| `references` | List of retrieved document chunks (strings) |

All entries are persisted to `remem_store.json` after every `remember()` call.

### Why Responses Are Not Stored During Retrieval Reuse

On `RETRIEVAL_REUSED`, the pipeline calls the LLM to generate a new answer for a slightly different question. Storing that answer would pollute the cache: the stored entry would now represent the original question (low similarity) but hold an answer to a paraphrase. On future lookups, the closest stored entry for the original question would return an answer optimized for the paraphrase.

The original cache entry is clean and correct. It should not be replaced.

---

## API Documentation

### `GET /`

Health check.

**Response**
```json
{
  "status": "RAG+remem API running"
}
```

---

### `GET /metrics`

Returns aggregate statistics for the current server session.

**Response**
```json
{
  "response_hits": 26,
  "retrieval_hits": 3,
  "misses": 13,
  "total_requests": 42,
  "response_hit_rate": "61.9%",
  "retrieval_hit_rate": "7.1%",
  "miss_rate": "31.0%"
}
```

| Field | Description |
|---|---|
| `response_hits` | Requests served from cached response (FAISS + LLM both skipped) |
| `retrieval_hits` | Requests where cached context was reused (FAISS skipped, LLM called) |
| `misses` | Requests that ran the full pipeline |
| `total_requests` | Sum of all three |
| `response_hit_rate` | Percentage of total served as response hits |
| `retrieval_hit_rate` | Percentage of total served as retrieval hits |
| `miss_rate` | Percentage of total that ran full pipeline |

---

### `POST /ask`

Submit a question and receive an answer.

**Request**
```json
{
  "question": "What is JWT?"
}
```

**Response**
```json
{
  "answer": "JWT (JSON Web Token) is a compact, self-contained token...",
  "cache_status": "MISS",
  "similarity_score": 0.0,
  "reason": "No previous match found"
}
```

| Field | Type | Description |
|---|---|---|
| `answer` | string | The generated (or cached) answer |
| `cache_status` | string | `MISS`, `RESPONSE_HIT`, or `RETRIEVAL_HIT` |
| `similarity_score` | float | Cosine similarity to closest stored query (0.0–1.0) |
| `reason` | string | Human-readable explanation of the cache decision |

**Error Response**
```json
{
  "error": "Internal server error"
}
```

---

## Installation

### Prerequisites

- Python 3.10 or higher
- A Groq API key ([console.groq.com](https://console.groq.com))

### Steps

**1. Clone the repository**

```bash
git clone https://github.com/your-username/rag-ai-agent.git
cd rag-ai-agent
```

**2. Create and activate a virtual environment**

```bash
python -m venv venv

# Windows
venv\Scripts\activate

# macOS / Linux
source venv/bin/activate
```

**3. Install dependencies**

```bash
pip install -r requirements.txt
```

The `requirements.txt` includes:
```
fastapi
uvicorn
python-dotenv
langchain-groq==0.1.6
numpy
remem @ git+https://github.com/harshvardhansingh7/unuseful.git
```

You also need `fastembed` and `faiss-cpu` for the remem-ai backend:

```bash
pip install fastembed faiss-cpu
```

**4. Configure environment variables**

Create a `.env` file in the project root:

```
GROQ_API_KEY=your_groq_api_key_here
```

---

## Running the Project

There are two independent backends. Each has its own frontend. They can run at the same time since they use different ports.

### Running the Normal RAG

The baseline RAG uses keyword-based document matching and serves the original frontend.

| Property | Value |
|---|---|
| Backend file | `backend.py` |
| Frontend file | `frontend/index.html` |
| Port | 8000 |

**Start the backend**

```bash
uvicorn backend:app --port 8000 --reload
```

**Open the frontend**

Open `frontend/index.html` directly in your browser. The frontend's `script.js` calls `http://127.0.0.1:8000/ask`.

---

### Running the RAG + remem-ai

The remem-ai backend uses FAISS for semantic retrieval and remem-ai for caching. On the first run, it downloads the embedding model (~130 MB) and builds the FAISS index. Subsequent starts load from disk and are near-instant.

| Property | Value |
|---|---|
| Backend file | `backend_remem.py` |
| Frontend file | `frontend/index_remem.html` |
| Port | 8002 |

**Start the backend**

```bash
uvicorn backend_remem:app --port 8002 --reload
```

**First run output**

```
Loading embedding model: BAAI/bge-small-en-v1.5
Loaded 17 document chunks
Building FAISS index — embedding all documents (first run only)...
RAG+remem pipeline ready on port 8002
```

**Subsequent run output**

```
Loaded 17 document chunks
Loading persisted FAISS index...
FAISS index loaded (17 vectors)
RAG+remem pipeline ready on port 8002
```

**Open the frontend**

Open `frontend/index_remem.html` directly in your browser. The frontend's `script_remem.js` calls `http://127.0.0.1:8002/ask`.

> **Important:** `index.html` and `index_remem.html` are distinct files pointing to different ports. Do not mix them.

---

## Example Queries

### Cache Miss (first-time query)

```bash
curl -s -X POST http://127.0.0.1:8002/ask \
  -H "Content-Type: application/json" \
  -d '{"question": "What is JWT?"}'
```

```json
{
  "answer": "JWT (JSON Web Token) is a compact, URL-safe means of...",
  "cache_status": "MISS",
  "similarity_score": 0.0,
  "reason": "No previous match found"
}
```

The full pipeline ran: FAISS searched for relevant document chunks, the LLM generated an answer, and the result was stored in remem-ai.

---

### Response Reuse (exact or near-exact repeat)

```bash
curl -s -X POST http://127.0.0.1:8002/ask \
  -H "Content-Type: application/json" \
  -d '{"question": "What is JWT?"}'
```

```json
{
  "answer": "JWT (JSON Web Token) is a compact, URL-safe means of...",
  "cache_status": "RESPONSE_HIT",
  "similarity_score": 1.0,
  "reason": "Exact match found"
}
```

remem-ai detected similarity 1.0. The same answer was returned immediately. No FAISS search. No LLM call.

---

### Retrieval Reuse (related but distinct question)

```bash
curl -s -X POST http://127.0.0.1:8002/ask \
  -H "Content-Type: application/json" \
  -d '{"question": "Explain RAG architecture in detail"}'
```

```json
{
  "answer": "RAG (Retrieval-Augmented Generation) is a technique that...",
  "cache_status": "RETRIEVAL_HIT",
  "similarity_score": 0.8636,
  "reason": "Similar retrieval context found"
}
```

remem-ai found a previously stored query with similarity 0.8636. FAISS was skipped — the cached context chunks were reused — and the LLM generated a fresh answer to the new phrasing.

---

## Metrics

The `/metrics` endpoint is available at `http://127.0.0.1:8002/metrics`. It reports aggregate statistics for the current server process (resets on restart).

```bash
curl http://127.0.0.1:8002/metrics
```

```json
{
  "response_hits": 26,
  "retrieval_hits": 3,
  "misses": 13,
  "total_requests": 42,
  "response_hit_rate": "61.9%",
  "retrieval_hit_rate": "7.1%",
  "miss_rate": "31.0%"
}
```

**How to read these numbers:**

- A high `response_hit_rate` means users are asking many semantically similar questions — remem-ai is eliminating both FAISS and LLM work for most requests.
- A moderate `retrieval_hit_rate` means users are asking related but differently-phrased questions — FAISS is being skipped but the LLM is still running.
- A high `miss_rate` is normal early in a session when the cache is cold. It drops as more questions accumulate in the cache.

After a warm session the cache persists to `remem_store.json`, so even after a server restart, previously seen queries will continue to hit.

---

## Future Improvements

**Multi-document knowledge bases**
The current system reads a single `knowledge.txt`. Extending `DocumentLoader` to accept directories or multiple files, with per-file metadata, would support larger and domain-specific knowledge bases.

**Namespace-aware caching**
remem-ai supports namespaces. Separating cache entries by topic or user session would allow more precise reuse decisions, particularly in multi-tenant deployments.

**Streaming responses**
The current LLM call waits for the complete response before returning. Adding server-sent events (SSE) or WebSocket streaming would improve perceived latency for longer answers.

**Cache eviction policy**
`remem_store.json` grows indefinitely. Implementing a maximum-size policy (evict least recently used entries) or a TTL-based expiry would be appropriate for production use.

**Similarity threshold tuning**
The current thresholds (`response_threshold=0.95`, `retrieval_threshold=0.80`) were calibrated for `bge-small-en-v1.5`. If the embedding model is swapped, these values should be re-evaluated on representative query pairs.

**Docker Compose**
The included `Dockerfile` covers only the baseline backend. Adding a `docker-compose.yml` that builds and starts both backends simultaneously would simplify deployment.

**Evaluation dataset**
Maintaining a golden-set of question-answer pairs from the knowledge base would allow automated regression testing whenever the embedding model, thresholds, or LLM are changed.
