class VectorStore:

    def create(self, documents):
        return SimpleVectorStore(documents)


class SimpleVectorStore:

    def __init__(self, documents):
        self.documents = documents

    def as_retriever(self, search_kwargs=None):
        return SimpleRetriever(self.documents)


class SimpleRetriever:

    def __init__(self, documents):
        self.documents = documents

    def invoke(self, query):
        query_words = set(query.lower().split())

        scored_docs = []

        for doc in self.documents:
            content = doc.page_content.lower()
            score = sum(1 for word in query_words if word in content)

            scored_docs.append((score, doc))

        # sort by score (descending)
        scored_docs.sort(key=lambda x: x[0], reverse=True)

        # return top 5
        return [doc for _, doc in scored_docs[:5]]