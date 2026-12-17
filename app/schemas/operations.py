from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class IncidentCreate(BaseModel):
    title: str = Field(min_length=4, max_length=240)
    service: str = Field(min_length=2, max_length=120)
    severity: Literal["low", "medium", "high", "critical"] = "medium"
    endpoint: str | None = Field(default=None, max_length=500)
    status_code: int | None = Field(default=None, ge=100, le=599)
    error_message: str | None = Field(default=None, max_length=4000)
    logs: str | None = Field(default=None, max_length=12000)
    description: str = Field(min_length=4, max_length=8000)


class IncidentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    service: str
    severity: str
    status: str
    endpoint: str | None
    status_code: int | None
    error_message: str | None
    logs: str | None
    description: str
    category: str | None
    confirmed_facts: list[str]
    hypotheses: list[str]
    recommendations: list[str]
    report: str | None
    created_at: datetime


class IncidentInvestigation(BaseModel):
    incident: IncidentRead
    sources: list[dict[str, Any]] = Field(default_factory=list)


class AgentRunRequest(BaseModel):
    request: str = Field(min_length=8, max_length=4000)


class AgentRunRead(BaseModel):
    id: UUID
    request: str
    status: str
    plan: list[dict[str, Any]]
    result: dict[str, Any] | None
    error: str | None
    created_at: datetime
    finished_at: datetime | None
    tool_executions: list[dict[str, Any]] = Field(default_factory=list)


class ApprovalRead(BaseModel):
    id: UUID
    agent_run_id: UUID | None
    action: str
    reason: str
    impact: str
    payload: dict[str, Any]
    status: str
    reviewed_by: str | None
    result: dict[str, Any] | None
    created_at: datetime
    reviewed_at: datetime | None


class TicketRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    description: str
    priority: str
    status: str
    incident_id: UUID | None
    created_at: datetime


class AnalyticsOverview(BaseModel):
    total_ai_requests: int
    successful_ai_requests: int
    failed_ai_requests: int
    open_incidents: int
    pending_approvals: int
    tickets_created: int
    tool_success_rate: float
    average_tool_duration_ms: float
