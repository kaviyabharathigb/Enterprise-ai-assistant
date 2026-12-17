from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.core.security import Principal, get_current_principal, require_admin
from app.core.config import get_settings
from app.db.session import get_db_session
from app.integrations.vector.store import vector_store
from app.repositories.document_repository import document_repository
from app.schemas.document import (
    DocumentRead,
    DocumentSearchRequest,
    DocumentSearchResponse,
    SourceCitation,
)
from app.services.document_service import (
    DocumentInputError,
    DocumentProcessingError,
    DuplicateDocumentError,
    document_service,
)
from app.services.rag_service import RAGSearchError, rag_service

router = APIRouter(prefix="/api/v1/documents", tags=["Knowledge Base"], dependencies=[Depends(get_current_principal)])


@router.post("/upload", response_model=DocumentRead, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    session: Session = Depends(get_db_session),
    principal: Principal = Depends(get_current_principal),
) -> DocumentRead:
    require_admin(principal)
    content = await file.read(get_settings().max_upload_size_bytes + 1)
    await file.close()
    if len(content) > get_settings().max_upload_size_bytes:
        raise HTTPException(status_code=413, detail="The uploaded file exceeds the configured size limit")

    try:
        document = document_service.ingest(session, file.filename or "", content)
    except DuplicateDocumentError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except DocumentInputError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except DocumentProcessingError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return DocumentRead.model_validate(document)


@router.get("", response_model=list[DocumentRead])
def list_documents(
    limit: int = Query(default=100, ge=1, le=500),
    session: Session = Depends(get_db_session),
) -> list[DocumentRead]:
    documents = document_repository.list_recent(session, limit=limit)
    return [DocumentRead.model_validate(document) for document in documents]


@router.post("/search", response_model=DocumentSearchResponse)
def search_documents(
    request: DocumentSearchRequest,
    session: Session = Depends(get_db_session),
) -> DocumentSearchResponse:
    try:
        results = rag_service.search(session, request.query, limit=request.limit)
    except RAGSearchError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return DocumentSearchResponse(
        results=[
            SourceCitation(
                document_id=result.document_id,
                filename=result.filename,
                chunk_index=result.chunk_index,
                excerpt=result.excerpt,
                similarity=result.similarity,
            )
            for result in results
        ]
    )


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: UUID,
    session: Session = Depends(get_db_session),
    principal: Principal = Depends(get_current_principal),
) -> Response:
    require_admin(principal)
    document = document_repository.get(session, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    try:
        vector_store.delete_document(session, document_id)
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Vector index is temporarily unavailable") from exc
    document_repository.delete(session, document)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
