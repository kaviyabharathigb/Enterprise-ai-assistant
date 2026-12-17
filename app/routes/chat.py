import logging
from time import monotonic

from fastapi import APIRouter, Depends, HTTPException
from google.genai.errors import ServerError
from sqlalchemy.orm import Session

from app.db.session import get_db_session
from app.core.security import Principal, get_current_principal
from app.integrations.gemini.client import GeminiConfigurationError
from app.repositories.conversation_repository import conversation_repository
from app.schemas.chat import ChatRequest, ChatResponse
from app.schemas.document import SourceCitation
from app.services.ai_service import ai_service
from app.services.metrics_service import record_ai_request
from app.services.rag_service import RAGSearchError, rag_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["AI Chat"], dependencies=[Depends(get_current_principal)])


@router.post("/chat", response_model=ChatResponse)
def chat(
    request: ChatRequest,
    session: Session = Depends(get_db_session),
    principal: Principal = Depends(get_current_principal),
) -> ChatResponse:
    started_at = monotonic()
    is_new_conversation = request.conversation_id is None
    if is_new_conversation:
        title = request.message.strip().splitlines()[0][:200]
        conversation = conversation_repository.create(session, title=title, owner_id=principal.user_id)
    else:
        conversation = conversation_repository.get(session, request.conversation_id, owner_id=principal.user_id, is_admin=principal.role == "admin")
        if conversation is None:
            raise HTTPException(status_code=404, detail="Conversation not found")

    prior_messages = conversation_repository.get_messages(session, conversation.id)
    history = [(message.role, message.content) for message in prior_messages]
    conversation_id = conversation.id
    # Release the read transaction while Gemini is generating a response.
    session.rollback()

    try:
        retrieved_sources = rag_service.search(session, request.message)
        source_citations = [
            SourceCitation(
                document_id=source.document_id,
                filename=source.filename,
                chunk_index=source.chunk_index,
                excerpt=source.excerpt,
                similarity=source.similarity,
            )
            for source in retrieved_sources
        ]
        references = [
            (
                f"[S{index}] {source.filename}, chunk {source.chunk_index + 1}",
                source.excerpt,
            )
            for index, source in enumerate(source_citations, start=1)
        ]
        reply = ai_service.generate_response(request.message, history, references)
        conversation_repository.add_exchange(
            session,
            conversation_id,
            user_content=request.message,
            assistant_content=reply,
            sources=[source.model_dump(mode="json") for source in source_citations],
        )
        record_ai_request(session, started_at, succeeded=True)
        return ChatResponse(
            success=True,
            reply=reply,
            conversation_id=conversation_id,
            sources=source_citations,
        )
    except RAGSearchError as exc:
        record_ai_request(session, started_at, succeeded=False)
        if is_new_conversation:
            session.rollback()
            conversation_repository.delete(session, conversation)
        logger.error("Knowledge-base search failed")
        raise HTTPException(
            status_code=503,
            detail="Knowledge-base search is temporarily unavailable.",
        ) from exc
    except GeminiConfigurationError as exc:
        record_ai_request(session, started_at, succeeded=False)
        if is_new_conversation:
            session.rollback()
            conversation_repository.delete(session, conversation)
        logger.error("Gemini is not configured")
        raise HTTPException(
            status_code=503,
            detail="AI service is not configured. Set GEMINI_API_KEY on the server.",
        ) from exc
    except ServerError as exc:
        record_ai_request(session, started_at, succeeded=False)
        if is_new_conversation:
            session.rollback()
            conversation_repository.delete(session, conversation)
        logger.warning("Gemini is temporarily unavailable (%s): %s", exc.code, exc.message)
        raise HTTPException(
            status_code=503,
            detail="Gemini is temporarily overloaded. Please retry shortly.",
        ) from exc
    except Exception as exc:
        record_ai_request(session, started_at, succeeded=False)
        if is_new_conversation:
            session.rollback()
            conversation_repository.delete(session, conversation)
        logger.exception("Gemini request failed")
        raise HTTPException(
            status_code=502,
            detail="AI service is temporarily unavailable. Check server logs.",
        ) from exc
