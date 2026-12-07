from pathlib import Path

try:
    import chromadb
    from chromadb.config import Settings as ChromaSettings
    CHROMA_AVAILABLE = True
except Exception:
    chromadb = None
    CHROMA_AVAILABLE = False

from .embeddings import LocalHashEmbeddings


class VectorStore:
    def __init__(self, persist_directory: str):
        self.embedding = LocalHashEmbeddings()
        self.persist_directory = persist_directory
        Path(persist_directory).mkdir(parents=True, exist_ok=True)
        self._collection = None
        self._memory = {}
        if CHROMA_AVAILABLE:
            client = chromadb.PersistentClient(
                path=persist_directory,
                settings=ChromaSettings(anonymized_telemetry=False),
            )
            self._collection = client.get_or_create_collection(
                "studypal_documents",
                metadata={"hnsw:space": "cosine"},
            )

    def add_document_chunks(self, document_id: int, user_id: int, semester_id: int,
                            subject_id: int, filename: str, chunks: list[dict]):
        ids = [f"{document_id}-{index}" for index in range(len(chunks))]
        documents = [chunk["text"] for chunk in chunks]
        embeddings = self.embedding.embed_documents(documents)
        metadatas = [{
            "document_id": document_id,
            "user_id": user_id,
            "semester_id": semester_id,
            "subject_id": subject_id,
            "filename": filename,
            "page": chunk["page"] if chunk["page"] is not None else -1,
        } for chunk in chunks]
        if self._collection:
            self._collection.upsert(ids=ids, documents=documents, embeddings=embeddings, metadatas=metadatas)
        else:
            for chunk_id, document, metadata, vector in zip(ids, documents, metadatas, embeddings):
                self._memory[chunk_id] = (document, metadata, vector)

    def delete_document(self, document_id: int):
        if self._collection:
            self._collection.delete(where={"document_id": document_id})
        else:
            for chunk_id, (_, metadata, _) in list(self._memory.items()):
                if metadata["document_id"] == document_id:
                    del self._memory[chunk_id]

    def search(self, query: str, user_id: int, n_results: int = 5,
               document_ids: list[int] | None = None,
               semester_id: int | None = None, subject_id: int | None = None):
        filters = [{"user_id": user_id}]
        if semester_id is not None:
            filters.append({"semester_id": semester_id})
        if subject_id is not None:
            filters.append({"subject_id": subject_id})
        if document_ids:
            filters.append({"document_id": {"$in": document_ids}})
        where = filters[0] if len(filters) == 1 else {"$and": filters}
        if self._collection:
            result = self._collection.query(
                query_embeddings=[self.embedding.embed_query(query)],
                n_results=n_results,
                where=where,
                include=["documents", "metadatas", "distances"],
            )
            rows = []
            if result["documents"]:
                for text, metadata, distance in zip(result["documents"][0], result["metadatas"][0], result["distances"][0]):
                    rows.append({"text": text, "metadata": metadata, "distance": distance})
            return rows

        query_vector = self.embedding.embed_query(query)
        matches = []
        for _, (text, metadata, vector) in self._memory.items():
            if metadata["user_id"] != user_id:
                continue
            if semester_id is not None and metadata["semester_id"] != semester_id:
                continue
            if subject_id is not None and metadata["subject_id"] != subject_id:
                continue
            if document_ids and metadata["document_id"] not in document_ids:
                continue
            dot = sum(a * b for a, b in zip(query_vector, vector))
            matches.append((dot, text, metadata))
        matches.sort(key=lambda item: item[0], reverse=True)
        return [{"text": text, "metadata": metadata, "distance": 1 - score} for score, text, metadata in matches[:n_results]]
