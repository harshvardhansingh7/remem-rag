from dotenv import load_dotenv
load_dotenv()

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from rag.document_loader import DocumentLoader
from rag.rag_pipeline import RAGPipeline

import traceback

app = FastAPI()

# ✅ CORS (allow all for now)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ✅ Request model
class QuestionRequest(BaseModel):
    question: str


# ✅ Global RAG object
rag = None


# ✅ Lightweight vector store (NO FAISS / NO embeddings)
class SimpleVectorStore:
    def __init__(self, docs):
        self.docs = docs

    def as_retriever(self):
        return self

    def invoke(self, query):
        # return all docs (simple fallback)
        return self.docs


# ✅ Startup initialization (SAFE)
@app.on_event("startup")
def init_rag():
    global rag

    try:
        print("🚀 Starting RAG initialization...")

        loader = DocumentLoader()
        print("📄 Loading documents...")

        docs = loader.load("./data/knowledge.txt")
        print(f"✅ Loaded {len(docs)} documents")

        print("🧠 Creating simple vector store...")
        vector_store = SimpleVectorStore(docs)
        print("✅ Vector store ready")

        print("🤖 Initializing RAG pipeline...")
        rag = RAGPipeline(vector_store)
        print("✅ RAG pipeline ready")

    except Exception as e:
        print("❌ ERROR DURING STARTUP")
        traceback.print_exc()


# ✅ Health check
@app.get("/")
def health():
    return {"status": "RAG API running 🚀"}


# ✅ Ask API
@app.post("/ask")
def ask_question(data: QuestionRequest):
    try:
        if rag is None:
            return {"error": "RAG not initialized properly"}

        if not data.question.strip():
            return {"answer": "Please provide a valid question"}

        answer = rag.ask(data.question)
        return {"answer": answer}

    except Exception as e:
        print("❌ ERROR IN /ask API")
        traceback.print_exc()
        return {"error": "Internal server error"}