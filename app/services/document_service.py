import hashlib
import logging
import re
import unicodedata
from io import BytesIO
from pathlib import PurePosixPath
from uuid import UUID

from pypdf import PdfReader
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.integrations.vector.store import get_vector_store
from app.models.document import Document
from app.repositories.document_repository import DocumentRepository, document_repository

logger = logging.getLogger(__name__)

SUPPORTED_TYPES = {
    ".pdf": "application/pdf",
    ".txt": "text/plain",
    ".md": "text/markdown",
}


class DocumentInputError(ValueError):
    """Raised when an upload cannot be safely extracted or chunked."""


class DuplicateDocumentError(ValueError):
    """Raised when identical content is already indexed."""


class DocumentProcessingError(RuntimeError):
    """Raised when the vector index or metadata store cannot process a document."""


def chunk_text(text: str, chunk_size: int = 1200, overlap: int = 150) -> list[str]:
    if chunk_size <= 0 or overlap < 0 or overlap >= chunk_size:
        raise ValueError("Chunk size and overlap are not a valid combination")

    normalized = normalize_text(text)
    chunks: list[str] = []
    start = 0
    while start < len(normalized):
        end = min(start + chunk_size, len(normalized))
        if end < len(normalized):
            boundary_start = start + chunk_size // 2
            boundaries = [
                (normalized.rfind(separator, boundary_start, end), len(separator))
                for separator in ("\n\n", "\n", ". ", " ")
            ]
            boundary, separator_length = max(boundaries, key=lambda item: item[0])
            if boundary > start:
                end = boundary + separator_length

        chunk = normalized[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= len(normalized):
            break

        next_start = max(start + 1, end - overlap)
        while next_start < len(normalized) and normalized[next_start].isspace():
            next_start += 1
        start = next_start
    return chunks


def normalize_text(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).replace("\x00", " ")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[\t\f\v ]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


class DocumentService:
    def __init__(
        self,
        repository: DocumentRepository | None = None,
        vector_store=None,
        settings: Settings | None = None,
    ) -> None:
        self._repository = repository or document_repository
        self._settings = settings or get_settings()
        self._vector_store = vector_store or get_vector_store(self._settings)

    def ingest(
        self,
        session: Session,
        filename: str,
        content: bytes,
    ) -> Document:
        safe_filename = self._safe_filename(filename)
        suffix = PurePosixPath(safe_filename).suffix.lower()
        if suffix not in SUPPORTED_TYPES:
            raise DocumentInputError("Only PDF, TXT, and Markdown files are supported")
        if not content:
            raise DocumentInputError("The uploaded file is empty")
        if len(content) > self._settings.max_upload_size_bytes:
            raise DocumentInputError("The uploaded file exceeds the configured size limit")

        checksum = hashlib.sha256(content).hexdigest()
        if self._repository.find_by_checksum(session, checksum) is not None:
            raise DuplicateDocumentError("A document with identical content is already indexed")

        try:
            document = self._repository.create_processing(
                session,
                filename=safe_filename,
                media_type=SUPPORTED_TYPES[suffix],
                checksum=checksum,
            )
        except IntegrityError as exc:
            session.rollback()
            raise DuplicateDocumentError(
                "A document with identical content is already indexed"
            ) from exc

        try:
            extracted_text = self._extract_text(suffix, content)
            chunks = chunk_text(
                extracted_text,
                chunk_size=self._settings.rag_chunk_size,
                overlap=self._settings.rag_chunk_overlap,
            )
            if not chunks:
                raise DocumentInputError("No readable text was found in the uploaded file")

            self._vector_store.add_document(session, document.id, safe_filename, chunks)
            return self._repository.mark_ready(session, document, chunks)
        except DocumentInputError:
            self._vector_store.delete_document(session, document.id)
            self._repository.mark_failed(session, document.id, "invalid_document_content")
            raise
        except Exception as exc:
            try:
                self._vector_store.delete_document(session, document.id)
            except Exception:
                logger.warning("Could not remove partial vectors for document %s", document.id)
            self._repository.mark_failed(session, document.id, "document_processing_failed")
            logger.exception("Document ingestion failed for document %s", document.id)
            raise DocumentProcessingError(
                "Document processing failed. Check server logs for details."
            ) from exc

    @staticmethod
    def _safe_filename(filename: str) -> str:
        normalized = filename.replace("\\", "/")
        safe_name = PurePosixPath(normalized).name.strip()
        safe_name = re.sub(r"[\x00-\x1f\x7f]", "", safe_name)
        if not safe_name or safe_name in {".", ".."}:
            raise DocumentInputError("A valid filename is required")
        return safe_name[:255]

    @staticmethod
    def _extract_text(suffix: str, content: bytes) -> str:
        if suffix in {".txt", ".md"}:
            try:
                return normalize_text(content.decode("utf-8-sig"))
            except UnicodeDecodeError as exc:
                raise DocumentInputError("Text documents must use UTF-8 encoding") from exc

        try:
            reader = PdfReader(BytesIO(content), strict=False)
            if reader.is_encrypted:
                raise DocumentInputError("Encrypted PDFs cannot be processed")
            page_text = [page.extract_text() or "" for page in reader.pages]
            return normalize_text("\n\n".join(page_text))
        except DocumentInputError:
            raise
        except Exception as exc:
            raise DocumentInputError("The PDF could not be read") from exc


document_service = DocumentService()
