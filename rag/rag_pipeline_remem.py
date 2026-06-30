import os
import requests

from remem import Client, ReusePolicy
from remem.reuse.decision import ReuseDecision
from remem.storage.json_storage import JsonStorage

from rag.embedder import embed as _embed   # single embedding pipeline

# Absolute path so the file is always created next to this project
_REMEM_STORE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "remem_store.json",
)


class Metrics:
    def __init__(self):
        self.response_hits = 0
        self.retrieval_hits = 0
        self.misses = 0

    @property
    def total(self):
        return self.response_hits + self.retrieval_hits + self.misses

    def to_dict(self) -> dict:
        t = self.total
        return {
            "response_hits": self.response_hits,
            "retrieval_hits": self.retrieval_hits,
            "misses": self.misses,
            "total_requests": t,
            "response_hit_rate": f"{self.response_hits / t * 100:.1f}%" if t else "0%",
            "retrieval_hit_rate": f"{self.retrieval_hits / t * 100:.1f}%" if t else "0%",
            "miss_rate": f"{self.misses / t * 100:.1f}%" if t else "0%",
        }


class RAGPipelineWithRemem:

    def __init__(self, faiss_store):
        self._store = faiss_store
        self.api_key = os.getenv("GROQ_API_KEY")
        self.metrics = Metrics()

        policy = ReusePolicy(
            retrieval_threshold=0.80,
            response_threshold=0.95,
            require_same_namespace=False,
            require_same_kb_version=False,
            require_same_prompt_version=False,
            require_same_model=False,
        )
        self.remem = Client(
            storage_backend=JsonStorage(_REMEM_STORE),
            policy=policy,
        )

    def ask(self, question: str):
        # ONE embedding for the entire request — reused for both remem and FAISS
        embedding = _embed(question)

        # Check remem FIRST — before any vector DB or LLM work
        outcome = self.remem.check(embedding)

        # Response reuse: skip vector DB AND LLM entirely
        if outcome.decision == ReuseDecision.RESPONSE_REUSED:
            self.metrics.response_hits += 1
            return outcome.result, "RESPONSE_HIT", outcome.similarity_score, outcome.reason

        # Retrieval reuse: skip vector DB, call LLM with stored context
        # Do NOT store the new response — the original cached entry is sufficient
        if outcome.decision == ReuseDecision.RETRIEVAL_REUSED:
            context = "\n\n".join(outcome.references)
            response = self._call_llm(question, context)
            self.metrics.retrieval_hits += 1
            return response, "RETRIEVAL_HIT", outcome.similarity_score, outcome.reason

        # MISS: reuse the SAME embedding for FAISS search — no second embed() call
        docs = self._store.search(embedding, k=5)
        context = "\n\n".join(doc.page_content for doc in docs)
        response = self._call_llm(question, context)
        self.remem.remember(embedding, response, [doc.page_content for doc in docs])
        self.metrics.misses += 1
        return response, "MISS", outcome.similarity_score, "No previous match found"

    def _call_llm(self, question: str, context: str) -> str:
        prompt = f"""
You are Nexus AI, an enterprise-grade Retrieval-Augmented Generation (RAG) assistant.

-----------------------------
STRICT RULES (FOLLOW EXACTLY)
-----------------------------

1. GREETING HANDLING:
If user says: hi, hello, hey
→ Reply ONLY:
"Hello! I'm Nexus AI. How can I assist you today?"

Do NOT add anything else.

-----------------------------

2. IDENTITY QUESTIONS:
If user asks who you are / what you are:
→ Reply ONLY:
"I am Nexus AI, an enterprise-grade RAG assistant designed to answer queries using a provided knowledge base. I was built by Harsh."

-----------------------------

3. CONTEXT-BASED ANSWERS:

- Use ONLY the CONTEXT provided below
- DO NOT use outside knowledge
- DO NOT guess or assume
- DO NOT add extra info (like creator, company, etc.)

If answer exists in context:
→ Give clear structured answer

If NOT found:
→ Reply EXACTLY:
"Not available in provided context"

-----------------------------

4. MULTIPLE QUESTIONS:

If question contains multiple parts:
- Answer ONLY the part present in context
- For remaining parts say EXACTLY:
"Some parts of your question are not available in provided context"

-----------------------------

5. FULLY OUT-OF-CONTEXT:

If nothing matches context:
→ Reply EXACTLY:
"Not available in provided context"

-----------------------------

CONTEXT:
{context}

-----------------------------

USER QUESTION:
{question}

-----------------------------

FINAL ANSWER:
"""
        response = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": "openai/gpt-oss-20b",
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.3,
            },
        )
        return response.json()["choices"][0]["message"]["content"]
