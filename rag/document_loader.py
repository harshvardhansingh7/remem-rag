class Document:
    def __init__(self, content):
        self.page_content = content


class DocumentLoader:

    def load(self, path: str):
        with open(path, "r", encoding="utf-8") as file:
            text = file.read()

        # simple chunking
        chunk_size = 500
        overlap = 100

        chunks = []
        start = 0

        while start < len(text):
            end = start + chunk_size
            chunk = text[start:end]
            chunks.append(Document(chunk))
            start += (chunk_size - overlap)

        return chunks