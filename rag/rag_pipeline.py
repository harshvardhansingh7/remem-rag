import os
import requests


class RAGPipeline:

    def __init__(self, vector_store):
        self.retriever = vector_store.as_retriever()
        self.api_key = os.getenv("GROQ_API_KEY")

    def ask(self, question: str) -> str:

        # Step 1: Retrieve documents
        docs = self.retriever.invoke(question)
        context = "\n\n".join(doc.page_content for doc in docs)

        # Step 2: Strong enterprise prompt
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

        # Step 3: Call Groq API
        response = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json"
            },
            json={
                "model": "openai/gpt-oss-20b",
                "messages": [
                    {"role": "user", "content": prompt}
                ],
                "temperature": 0.3
            }
        )

        result = response.json()

        return result["choices"][0]["message"]["content"]