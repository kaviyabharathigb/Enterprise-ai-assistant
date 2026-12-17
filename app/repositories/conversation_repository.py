from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.conversation import Conversation, Message


class ConversationRepository:
    """Database operations for conversations and their messages."""

    def create(self, session: Session, title: str = "New conversation", owner_id: UUID | None = None) -> Conversation:
        conversation = Conversation(title=title[:200] or "New conversation", owner_id=owner_id)
        session.add(conversation)
        session.commit()
        session.refresh(conversation)
        return conversation

    def get(self, session: Session, conversation_id: UUID, owner_id: UUID | None = None, is_admin: bool = True) -> Conversation | None:
        statement = select(Conversation).where(Conversation.id == conversation_id)
        if not is_admin:
            statement = statement.where(Conversation.owner_id == owner_id)
        return session.scalar(statement)

    def list_recent(self, session: Session, limit: int = 30, owner_id: UUID | None = None, is_admin: bool = True) -> list[Conversation]:
        statement = select(Conversation)
        if not is_admin:
            statement = statement.where(Conversation.owner_id == owner_id)
        statement = statement.order_by(Conversation.updated_at.desc()).limit(limit)
        return list(session.scalars(statement))

    def get_messages(self, session: Session, conversation_id: UUID) -> list[Message]:
        statement = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.sequence_number)
        )
        return list(session.scalars(statement))

    def add_message(
        self,
        session: Session,
        conversation: Conversation,
        role: str,
        content: str,
    ) -> Message:
        next_sequence = self._next_sequence(session, conversation.id)
        message = Message(
            conversation_id=conversation.id,
            role=role,
            content=content,
            sequence_number=next_sequence,
        )
        conversation.updated_at = datetime.now(timezone.utc)
        session.add(message)
        session.commit()
        session.refresh(message)
        return message

    def add_exchange(
        self,
        session: Session,
        conversation_id: UUID,
        user_content: str,
        assistant_content: str,
        sources: list[dict[str, Any]] | None = None,
    ) -> tuple[Message, Message]:
        conversation = session.scalar(
            select(Conversation)
            .where(Conversation.id == conversation_id)
            .with_for_update()
        )
        if conversation is None:
            raise ValueError("Conversation no longer exists")
        next_sequence = self._next_sequence(session, conversation_id)
        conversation.updated_at = datetime.now(timezone.utc)
        user_message = Message(
            conversation_id=conversation.id,
            role="user",
            content=user_content,
            sequence_number=next_sequence,
        )
        assistant_message = Message(
            conversation_id=conversation.id,
            role="assistant",
            content=assistant_content,
            sequence_number=next_sequence + 1,
            sources=sources or [],
        )
        session.add_all([user_message, assistant_message])
        session.commit()
        session.refresh(user_message)
        session.refresh(assistant_message)
        return user_message, assistant_message

    @staticmethod
    def _next_sequence(session: Session, conversation_id: UUID) -> int:
        last_sequence = session.scalar(
            select(func.max(Message.sequence_number)).where(
                Message.conversation_id == conversation_id
            )
        )
        return (last_sequence or 0) + 1

    def delete(self, session: Session, conversation: Conversation) -> None:
        session.delete(conversation)
        session.commit()


conversation_repository = ConversationRepository()
