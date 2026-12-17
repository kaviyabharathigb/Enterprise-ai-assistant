import logging
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.integrations.vector.store import get_vector_store
from app.repositories.document_repository import DocumentRepository, document_repository

logger = logging.getLogger(__name__)


class RAGSearchError(RuntimeError):
    """Raised when the local retrieval index cannot answer a search."""


@dataclass(frozen=True)
class RetrievedSource:
    document_id: UUID
    filename: str
    chunk_index: int
    excerpt: str
    similarity: float


class RAGService:
    def __init__(
        self,
        repository: DocumentRepository | None = None,
        vector_store=None,
        settings: Settings | None = None,
    ) -> None:
        self._repository = repository or document_repository
        self._settings = settings or get_settings()
        self._vector_store = vector_store or get_vector_store(self._settings)

    def search(self, session: Session, query: str, limit: int | None = None) -> list[RetrievedSource]:
        result_limit = limit or self._settings.rag_top_k
        try:
            matches = self._vector_store.search(session, query, result_limit)
            keys = {(match.document_id, match.chunk_index) for match in matches}
            chunks = self._repository.get_ready_chunks(session, keys)
            documents = self._repository.get_ready_documents(
                session,
                {document_id for document_id, _ in keys},
            )
        except Exception as exc:
            logger.exception("Knowledge-base retrieval failed")
            raise RAGSearchError("Knowledge-base retrieval is temporarily unavailable") from exc

        sources: list[RetrievedSource] = []
        for match in matches:
            key = (match.document_id, match.chunk_index)
            document = documents.get(match.document_id)
            chunk = chunks.get(key)
            if document is None or chunk is None:
                continue
            similarity = max(0.0, min(1.0, 1.0 - match.distance))
            sources.append(
                RetrievedSource(
                    document_id=document.id,
                    filename=document.filename,
                    chunk_index=chunk.chunk_index,
                    excerpt=chunk.content,
                    similarity=similarity,
                )
            )
        return sources


rag_service = RAGService()
