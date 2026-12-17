"""PostgreSQL vector index for cloud deployments."""

from functools import cached_property
from pathlib import Path
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from chromadb.utils.embedding_functions.onnx_mini_lm_l6_v2 import ONNXMiniLM_L6_V2

from app.core.config import Settings, get_settings
from app.integrations.vector.chroma_store import VectorMatch


class PgVectorStore:
    """Store MiniLM embeddings alongside relational data in PostgreSQL."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()

    @cached_property
    def _embedding_function(self) -> ONNXMiniLM_L6_V2:
        Path(self._settings.embedding_cache_directory).mkdir(parents=True, exist_ok=True)
        ONNXMiniLM_L6_V2.DOWNLOAD_PATH = str(self._settings.embedding_cache_directory)
        return ONNXMiniLM_L6_V2()

    def add_document(self, session: Session, document_id: UUID, filename: str, chunks: list[str]) -> None:
        if not chunks:
            raise ValueError("Cannot index a document without text chunks")
        session.execute(
            text("DELETE FROM document_vectors WHERE document_id = :document_id"),
            {"document_id": document_id},
        )
        embeddings = self._embedding_function(chunks)
        session.execute(
            text("""
                INSERT INTO document_vectors (document_id, chunk_index, embedding)
                VALUES (:document_id, :chunk_index, CAST(:embedding AS vector(384)))
            """),
            [
                {"document_id": document_id, "chunk_index": index,
                 "embedding": self._as_vector(embedding)}
                for index, embedding in enumerate(embeddings)
            ],
        )

    def search(self, session: Session, query: str, limit: int) -> list[VectorMatch]:
        embedding = self._embedding_function([query])[0]
        rows = session.execute(
            text("""
                SELECT v.document_id, v.chunk_index, c.content,
                       v.embedding <=> CAST(:query_embedding AS vector(384)) AS distance
                FROM document_vectors AS v
                JOIN documents AS d ON d.id = v.document_id AND d.status = 'ready'
                JOIN document_chunks AS c
                  ON c.document_id = v.document_id AND c.chunk_index = v.chunk_index
                ORDER BY v.embedding <=> CAST(:query_embedding AS vector(384))
                LIMIT :result_limit
            """),
            {"query_embedding": self._as_vector(embedding), "result_limit": limit},
        ).all()
        return [
            VectorMatch(UUID(str(row.document_id)), row.chunk_index, row.content, float(row.distance))
            for row in rows
        ]

    def delete_document(self, session: Session, document_id: UUID) -> None:
        session.execute(
            text("DELETE FROM document_vectors WHERE document_id = :document_id"),
            {"document_id": document_id},
        )

    def count(self, session: Session) -> int:
        return int(session.execute(text("SELECT count(*) FROM document_vectors")).scalar_one())

    @staticmethod
    def _as_vector(values) -> str:
        return "[" + ",".join(str(float(value)) for value in values) + "]"
