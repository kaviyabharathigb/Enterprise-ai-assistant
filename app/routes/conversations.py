from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.core.security import Principal, get_current_principal
from app.db.session import get_db_session
from app.repositories.conversation_repository import conversation_repository
from app.schemas.conversation import (
    ConversationCreate,
    ConversationDetail,
    ConversationSummary,
)

router = APIRouter(prefix="/api/v1/conversations", tags=["Conversations"], dependencies=[Depends(get_current_principal)])


@router.post("", response_model=ConversationSummary, status_code=status.HTTP_201_CREATED)
def create_conversation(
    request: ConversationCreate,
    session: Session = Depends(get_db_session),
    principal: Principal = Depends(get_current_principal),
) -> ConversationSummary:
    conversation = conversation_repository.create(session, request.title.strip(), owner_id=principal.user_id)
    return ConversationSummary.model_validate(conversation)


@router.get("", response_model=list[ConversationSummary])
def list_conversations(
    limit: int = Query(default=30, ge=1, le=100),
    session: Session = Depends(get_db_session),
    principal: Principal = Depends(get_current_principal),
) -> list[ConversationSummary]:
    conversations = conversation_repository.list_recent(session, limit=limit, owner_id=principal.user_id, is_admin=principal.role == "admin")
    return [ConversationSummary.model_validate(item) for item in conversations]


@router.get("/{conversation_id}", response_model=ConversationDetail)
def get_conversation(
    conversation_id: UUID,
    session: Session = Depends(get_db_session),
    principal: Principal = Depends(get_current_principal),
) -> ConversationDetail:
    conversation = conversation_repository.get(session, conversation_id, owner_id=principal.user_id, is_admin=principal.role == "admin")
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return ConversationDetail.model_validate(conversation)


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(
    conversation_id: UUID,
    session: Session = Depends(get_db_session),
    principal: Principal = Depends(get_current_principal),
) -> Response:
    conversation = conversation_repository.get(session, conversation_id, owner_id=principal.user_id, is_admin=principal.role == "admin")
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    conversation_repository.delete(session, conversation)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
