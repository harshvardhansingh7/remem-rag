from dotenv import load_dotenv
load_dotenv()

import os
import traceback

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from rag.document_loader import DocumentLoader
from rag.embedder import embed_batch
from rag.vector_store_faiss import FAISSStore
from rag.rag_pipeline_remem import RAGPipelineWithRemem

FAISS_DIR = "./faiss_index"

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class QuestionRequest(BaseModel):
    question: str


rag = None


@app.on_event("startup")
def init_rag():
    global rag
    try:
        print("Initializing RAG+remem...")

        loader = DocumentLoader()
        docs = loader.load("./data/knowledge.txt")
        print(f"Loaded {len(docs)} document chunks")

        # Load persisted FAISS index on subsequent starts; build on first run
        if os.path.exists(os.path.join(FAISS_DIR, "index.faiss")):
            print("Loading persisted FAISS index...")
            store = FAISSStore.load(FAISS_DIR)
            print(f"FAISS index loaded ({store._index.ntotal} vectors)")
        else:
            print("Building FAISS index — embedding all documents (first run only)...")
            store = FAISSStore.build(docs, embed_batch, dir_path=FAISS_DIR)

        rag = RAGPipelineWithRemem(store)
        print("RAG+remem pipeline ready on port 8002")

    except Exception:
        traceback.print_exc()


@app.get("/")
def health():
    return {"status": "RAG+remem API running"}


@app.get("/metrics")
def get_metrics():
    if rag is None:
        return {"error": "RAG not initialized"}
    return rag.metrics.to_dict()


@app.post("/ask")
def ask_question(data: QuestionRequest):
    try:
        if rag is None:
            return {"error": "RAG not initialized properly"}

        if not data.question.strip():
            return {"answer": "Please provide a valid question"}

        answer, cache_status, similarity_score, reason = rag.ask(data.question)
        return {
            "answer": answer,
            "cache_status": cache_status,
            "similarity_score": round(float(similarity_score), 4),
            "reason": reason,
        }

    except Exception:
        traceback.print_exc()
        return {"error": "Internal server error"}
