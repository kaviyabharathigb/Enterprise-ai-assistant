from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class DocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    filename: str
    media_type: str
    status: Literal["processing", "ready", "failed"]
    failure_reason: str | None
    chunk_count: int
    uploaded_at: datetime


class DocumentSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    limit: int = Field(default=4, ge=1, le=10)


class SourceCitation(BaseModel):
    document_id: UUID
    filename: str
    chunk_index: int
    excerpt: str
    similarity: float = Field(ge=0, le=1)


class DocumentSearchResponse(BaseModel):
    results: list[SourceCitation]
