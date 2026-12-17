from typing import Any

from pydantic import BaseModel, Field


class MCPToolCallRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    arguments: dict[str, Any] = Field(default_factory=dict)


class ApprovalDecision(BaseModel):
    """Approval decisions derive reviewer identity from the authenticated principal."""
