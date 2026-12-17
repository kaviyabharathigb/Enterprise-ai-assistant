from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from uuid import UUID

from sqlalchemy.orm import Session

import chromadb
from chromadb.utils.embedding_functions.onnx_mini_lm_l6_v2 import ONNXMiniLM_L6_V2

from app.core.config import Settings, get_settings

COLLECTION_NAME = "internal_documents"


@dataclass(frozen=True)
class VectorMatch:
    document_id: UUID
    chunk_index: int
    content: str
    distance: float


class ChromaVectorStore:
    """Persistent local Chroma index using Chroma's local default embeddings."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()

    @cached_property
    def _collection(self):
        persist_directory: Path = self._settings.chroma_persist_directory
        persist_directory.mkdir(parents=True, exist_ok=True)
        # Chroma's built-in local model has a fixed cache path; keep its files
        # under the project so local setup does not write to the user profile.
        ONNXMiniLM_L6_V2.DOWNLOAD_PATH = str(self._settings.embedding_cache_directory)
        client = chromadb.PersistentClient(
            path=str(persist_directory),
            settings=chromadb.Settings(anonymized_telemetry=False),
        )
        return client.get_or_create_collection(
            name=COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
        )

    def add_document(self, session: Session, document_id: UUID, filename: str, chunks: list[str]) -> None:
        if not chunks:
            raise ValueError("Cannot index a document without text chunks")
        self._collection.add(
            ids=[f"{document_id}:{index}" for index in range(len(chunks))],
            documents=chunks,
            metadatas=[
                {"document_id": str(document_id), "filename": filename, "chunk_index": index}
                for index in range(len(chunks))
            ],
        )

    def search(self, session: Session, query: str, limit: int) -> list[VectorMatch]:
        collection = self._collection
        count = collection.count()
        if count == 0:
            return []

        results = collection.query(
            query_texts=[query],
            n_results=min(limit, count),
            include=["documents", "metadatas", "distances"],
        )
        documents = results.get("documents", [[]])[0] or []
        metadatas = results.get("metadatas", [[]])[0] or []
        distances = results.get("distances", [[]])[0] or []
        matches: list[VectorMatch] = []
        for content, metadata, distance in zip(documents, metadatas, distances):
            if not content or not metadata:
                continue
            try:
                matches.append(
                    VectorMatch(
                        document_id=UUID(str(metadata["document_id"])),
                        chunk_index=int(metadata["chunk_index"]),
                        content=content,
                        distance=float(distance),
                    )
                )
            except (KeyError, TypeError, ValueError):
                continue
        return matches

    def delete_document(self, session: Session, document_id: UUID) -> None:
        self._collection.delete(where={"document_id": str(document_id)})

    def count(self, session: Session) -> int:
        return self._collection.count()


chroma_vector_store = ChromaVectorStore()
