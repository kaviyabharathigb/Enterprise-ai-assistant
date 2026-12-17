from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.schemas.document import SourceCitation


class ChatRequest(BaseModel):
    message: str = Field(
        min_length=1,
        max_length=4000,
        description="User message",
    )
    conversation_id: UUID | None = Field(default=None, description="Existing conversation to continue")

    @field_validator("message")
    @classmethod
    def strip_message(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Message must not be blank")
        return normalized


class ChatResponse(BaseModel):
    success: bool
    reply: str
    conversation_id: UUID
    sources: list[SourceCitation] = Field(default_factory=list)
