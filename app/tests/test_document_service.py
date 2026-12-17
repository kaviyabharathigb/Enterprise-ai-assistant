import unittest
from uuid import UUID

from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.db.base import Base
from app.integrations.vector.chroma_store import VectorMatch
from app.repositories.document_repository import DocumentRepository
from app.services.document_service import (
    DocumentInputError,
    DocumentProcessingError,
    DocumentService,
    DuplicateDocumentError,
    chunk_text,
)
from app.services.rag_service import RAGService


class FakeVectorStore:
    def __init__(self) -> None:
        self.documents: dict[UUID, tuple[str, list[str]]] = {}
        self.fail_add = False

    def add_document(self, session: Session, document_id: UUID, filename: str, chunks: list[str]) -> None:
        if self.fail_add:
            raise RuntimeError("vector index unavailable")
        self.documents[document_id] = (filename, chunks)

    def search(self, session: Session, query: str, limit: int) -> list[VectorMatch]:
        matches: list[VectorMatch] = []
        for document_id, (_filename, chunks) in self.documents.items():
            for chunk_index, content in enumerate(chunks):
                if any(term in content.lower() for term in query.lower().split()):
                    matches.append(VectorMatch(document_id, chunk_index, content, 0.1))
        return matches[:limit]

    def delete_document(self, session: Session, document_id: UUID) -> None:
        self.documents.pop(document_id, None)


class DocumentServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine(
            "sqlite+pysqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.session = Session(self.engine, expire_on_commit=False)
        self.repository = DocumentRepository()
        self.vector_store = FakeVectorStore()
        self.settings = Settings(
            _env_file=None,
            max_upload_size_bytes=4096,
            rag_chunk_size=200,
            rag_chunk_overlap=30,
            rag_top_k=4,
        )
        self.service = DocumentService(self.repository, self.vector_store, self.settings)

    def tearDown(self) -> None:
        self.session.close()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def test_chunk_text_normalizes_and_overlaps_long_content(self) -> None:
        text = ("Payment requests that receive HTTP 503 should use bounded exponential backoff. " * 8)
        chunks = chunk_text(text, chunk_size=200, overlap=30)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(chunk == chunk.strip() for chunk in chunks))
        self.assertTrue(set(chunks[0][-30:].split()) & set(chunks[1][:60].split()))

    def test_ingests_markdown_with_safe_name_and_persists_chunks(self) -> None:
        content = (
            "# Payment API runbook\n\n"
            "For a 503 response, retry with exponential backoff and jitter. "
            "Stop after the configured retry limit and inspect upstream health.\n"
        ).encode()
        document = self.service.ingest(
            self.session,
            "../private/payment-runbook.md",
            content,
        )
        self.assertEqual(document.filename, "payment-runbook.md")
        self.assertEqual(document.status, "ready")
        self.assertGreater(document.chunk_count, 0)
        self.assertEqual(len(document.chunks), document.chunk_count)
        self.assertIn(document.id, self.vector_store.documents)

    def test_rejects_unsupported_file_and_duplicate_content(self) -> None:
        with self.assertRaises(DocumentInputError):
            self.service.ingest(self.session, "notes.exe", b"content")
        self.service.ingest(self.session, "notes.txt", b"Synthetic operational notes.")
        with self.assertRaises(DuplicateDocumentError):
            self.service.ingest(self.session, "copy.txt", b"Synthetic operational notes.")

    def test_vector_failure_marks_document_failed_without_partial_vectors(self) -> None:
        self.vector_store.fail_add = True
        with self.assertLogs("app.services.document_service", level="ERROR"):
            with self.assertRaises(DocumentProcessingError):
                self.service.ingest(self.session, "notes.txt", b"Synthetic operational notes.")
        documents = self.repository.list_recent(self.session)
        self.assertEqual(len(documents), 1)
        self.assertEqual(documents[0].status, "failed")
        self.assertEqual(self.vector_store.documents, {})

    def test_rag_uses_only_ready_database_chunks_as_citations(self) -> None:
        document = self.service.ingest(
            self.session,
            "payment.md",
            b"Payment API 503 errors use exponential backoff.",
        )
        rag = RAGService(self.repository, self.vector_store, self.settings)
        results = rag.search(self.session, "payment 503")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].document_id, document.id)
        self.assertIn("exponential backoff", results[0].excerpt)


if __name__ == "__main__":
    unittest.main()
