from uuid import UUID

from sqlalchemy import select, tuple_
from sqlalchemy.orm import Session

from app.models.document import Document, DocumentChunk


class DocumentRepository:
    """Relational metadata and extracted text storage for the knowledge base."""

    def find_by_checksum(self, session: Session, checksum: str) -> Document | None:
        statement = select(Document).where(Document.sha256 == checksum)
        return session.scalar(statement)

    def get(self, session: Session, document_id: UUID) -> Document | None:
        return session.get(Document, document_id)

    def create_processing(
        self,
        session: Session,
        filename: str,
        media_type: str,
        checksum: str,
    ) -> Document:
        document = Document(
            filename=filename,
            media_type=media_type,
            sha256=checksum,
            status="processing",
            chunk_count=0,
        )
        session.add(document)
        session.commit()
        session.refresh(document)
        return document

    def mark_ready(self, session: Session, document: Document, chunks: list[str]) -> Document:
        document.status = "ready"
        document.failure_reason = None
        document.chunk_count = len(chunks)
        session.add_all(
            [
                DocumentChunk(
                    document_id=document.id,
                    chunk_index=index,
                    content=content,
                )
                for index, content in enumerate(chunks)
            ]
        )
        session.commit()
        session.refresh(document)
        return document

    def mark_failed(self, session: Session, document_id: UUID, reason: str) -> None:
        session.rollback()
        document = session.get(Document, document_id)
        if document is None:
            return
        document.status = "failed"
        document.failure_reason = reason[:100]
        session.commit()

    def list_recent(self, session: Session, limit: int = 100) -> list[Document]:
        statement = select(Document).order_by(Document.uploaded_at.desc()).limit(limit)
        return list(session.scalars(statement))

    def get_ready_documents(
        self,
        session: Session,
        document_ids: set[UUID],
    ) -> dict[UUID, Document]:
        if not document_ids:
            return {}
        statement = select(Document).where(
            Document.id.in_(document_ids),
            Document.status == "ready",
        )
        return {document.id: document for document in session.scalars(statement)}

    def get_ready_chunks(
        self,
        session: Session,
        chunk_keys: set[tuple[UUID, int]],
    ) -> dict[tuple[UUID, int], DocumentChunk]:
        if not chunk_keys:
            return {}
        statement = (
            select(DocumentChunk)
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(
                Document.status == "ready",
                tuple_(DocumentChunk.document_id, DocumentChunk.chunk_index).in_(chunk_keys),
            )
        )
        return {
            (chunk.document_id, chunk.chunk_index): chunk
            for chunk in session.scalars(statement)
        }

    def delete(self, session: Session, document: Document) -> None:
        session.delete(document)
        session.commit()


document_repository = DocumentRepository()
