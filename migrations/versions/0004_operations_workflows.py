"""Operations incidents, agent runs, approvals, tickets, and audit trail.

Revision ID: 0004_operations_workflows
Revises: 0003_message_sources
"""

from typing import Sequence, Union
from uuid import UUID

from alembic import op
import sqlalchemy as sa

revision: str = "0004_operations_workflows"
down_revision: Union[str, None] = "0003_message_sources"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "incidents",
        sa.Column("id", sa.Uuid(), primary_key=True), sa.Column("title", sa.String(240), nullable=False),
        sa.Column("service", sa.String(120), nullable=False), sa.Column("severity", sa.String(16), nullable=False),
        sa.Column("status", sa.String(24), nullable=False), sa.Column("endpoint", sa.String(500)),
        sa.Column("status_code", sa.Integer()), sa.Column("error_message", sa.Text()), sa.Column("logs", sa.Text()),
        sa.Column("description", sa.Text(), nullable=False), sa.Column("category", sa.String(100)),
        sa.Column("confirmed_facts", sa.JSON(), nullable=False), sa.Column("hypotheses", sa.JSON(), nullable=False),
        sa.Column("recommendations", sa.JSON(), nullable=False), sa.Column("report", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("severity IN ('low', 'medium', 'high', 'critical')", name="ck_incidents_severity"),
        sa.CheckConstraint("status IN ('open', 'investigating', 'resolved')", name="ck_incidents_status"),
    )
    op.create_index("ix_incidents_status_created", "incidents", ["status", "created_at"])
    op.create_table(
        "support_tickets",
        sa.Column("id", sa.Uuid(), primary_key=True), sa.Column("title", sa.String(240), nullable=False),
        sa.Column("description", sa.Text(), nullable=False), sa.Column("priority", sa.String(16), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("incident_id", sa.Uuid(), sa.ForeignKey("incidents.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('open', 'in_progress', 'closed')", name="ck_support_tickets_status"),
        sa.CheckConstraint("priority IN ('low', 'medium', 'high', 'urgent')", name="ck_support_tickets_priority"),
    )
    op.create_index("ix_support_tickets_status_created", "support_tickets", ["status", "created_at"])
    op.create_table(
        "agent_runs",
        sa.Column("id", sa.Uuid(), primary_key=True), sa.Column("request", sa.Text(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False), sa.Column("plan", sa.JSON(), nullable=False),
        sa.Column("result", sa.JSON()), sa.Column("error", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_agent_runs_status_created", "agent_runs", ["status", "created_at"])
    op.create_table(
        "tool_executions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("agent_run_id", sa.Uuid(), sa.ForeignKey("agent_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tool_name", sa.String(120), nullable=False), sa.Column("arguments", sa.JSON(), nullable=False),
        sa.Column("result", sa.JSON()), sa.Column("status", sa.String(24), nullable=False), sa.Column("error", sa.Text()),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_tool_executions_agent_run", "tool_executions", ["agent_run_id"])
    op.create_table(
        "approvals",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("agent_run_id", sa.Uuid(), sa.ForeignKey("agent_runs.id", ondelete="SET NULL")),
        sa.Column("action", sa.String(120), nullable=False), sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("impact", sa.Text(), nullable=False), sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False), sa.Column("reviewed_by", sa.String(200)),
        sa.Column("result", sa.JSON()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("status IN ('pending', 'approved', 'rejected', 'executed', 'failed')", name="ck_approvals_status"),
    )
    op.create_index("ix_approvals_status_created", "approvals", ["status", "created_at"])
    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Uuid(), primary_key=True), sa.Column("actor", sa.String(200), nullable=False),
        sa.Column("action", sa.String(120), nullable=False), sa.Column("entity_type", sa.String(120), nullable=False),
        sa.Column("entity_id", sa.String(100), nullable=False), sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_audit_logs_created", "audit_logs", ["created_at"])
    op.create_table(
        "projects",
        sa.Column("id", sa.Uuid(), primary_key=True), sa.Column("name", sa.String(200), nullable=False, unique=True),
        sa.Column("status", sa.String(40), nullable=False), sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        "tasks",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("project_id", sa.Uuid(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(240), nullable=False), sa.Column("status", sa.String(40), nullable=False),
        sa.Column("owner", sa.String(120), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_tasks_project_updated", "tasks", ["project_id", "updated_at"])
    op.create_table(
        "ai_request_events",
        sa.Column("id", sa.Uuid(), primary_key=True), sa.Column("outcome", sa.String(16), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False), sa.Column("model", sa.String(120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_ai_request_events_created", "ai_request_events", ["created_at"])

    incidents = sa.table(
        "incidents", sa.column("id", sa.Uuid()), sa.column("title", sa.String()), sa.column("service", sa.String()),
        sa.column("severity", sa.String()), sa.column("status", sa.String()), sa.column("endpoint", sa.String()),
        sa.column("status_code", sa.Integer()), sa.column("error_message", sa.Text()), sa.column("logs", sa.Text()),
        sa.column("description", sa.Text()), sa.column("category", sa.String()), sa.column("confirmed_facts", sa.JSON()),
        sa.column("hypotheses", sa.JSON()), sa.column("recommendations", sa.JSON()),
    )
    op.bulk_insert(incidents, [
        {"id": UUID("11111111-1111-4111-8111-111111111111"), "title": "Payment API elevated 503 responses", "service": "payments-api", "severity": "high", "status": "open", "endpoint": "POST /api/v1/payments", "status_code": 503, "error_message": "Upstream gateway timed out", "logs": "Synthetic: 503 rate increased to 8% over a 10 minute window. Gateway timeout observed; upstream root cause not yet confirmed.", "description": "Payment submissions are intermittently failing. The synthetic gateway log reports upstream timeouts; no recovery has been verified.", "category": "availability", "confirmed_facts": ["HTTP 503 responses were observed", "Synthetic logs report upstream gateway timeouts"], "hypotheses": ["The payment gateway or an upstream dependency may be degraded"], "recommendations": ["Check gateway health and correlated worker logs", "Use bounded retries with jitter only for idempotent operations", "Review circuit-breaker thresholds and alert coverage"]},
        {"id": UUID("22222222-2222-4222-8222-222222222222"), "title": "Authentication API rate limit spike", "service": "identity-api", "severity": "medium", "status": "investigating", "endpoint": "POST /oauth/token", "status_code": 429, "error_message": "Rate limit exceeded", "logs": "Synthetic: elevated 429 responses from one tenant during integration test window.", "description": "A burst of token requests from a synthetic integration environment exceeded the configured per-tenant limit.", "category": "capacity", "confirmed_facts": ["HTTP 429 responses were observed", "The spike was associated with a synthetic integration test"], "hypotheses": ["A retry loop may be increasing request volume"], "recommendations": ["Inspect client retry behavior", "Confirm tenant-specific rate limit configuration"]},
    ])
    projects = sa.table("projects", sa.column("id", sa.Uuid()), sa.column("name", sa.String()), sa.column("status", sa.String()), sa.column("summary", sa.Text()))
    project_id = UUID("33333333-3333-4333-8333-333333333333")
    op.bulk_insert(projects, [{"id": project_id, "name": "Payments reliability", "status": "at_risk", "summary": "Synthetic project to improve payment API reliability, incident response, and service health visibility."}])
    tasks = sa.table("tasks", sa.column("id", sa.Uuid()), sa.column("project_id", sa.Uuid()), sa.column("title", sa.String()), sa.column("status", sa.String()), sa.column("owner", sa.String()))
    op.bulk_insert(tasks, [
        {"id": UUID("44444444-4444-4444-8444-444444444444"), "project_id": project_id, "title": "Review gateway timeout telemetry", "status": "in_progress", "owner": "Platform team"},
        {"id": UUID("55555555-5555-4555-8555-555555555555"), "project_id": project_id, "title": "Document idempotent retry policy", "status": "todo", "owner": "Payments team"},
    ])


def downgrade() -> None:
    op.drop_index("ix_ai_request_events_created", table_name="ai_request_events")
    op.drop_table("ai_request_events")
    op.drop_index("ix_tasks_project_updated", table_name="tasks")
    op.drop_table("tasks")
    op.drop_table("projects")
    op.drop_index("ix_audit_logs_created", table_name="audit_logs")
    op.drop_table("audit_logs")
    op.drop_index("ix_approvals_status_created", table_name="approvals")
    op.drop_table("approvals")
    op.drop_index("ix_tool_executions_agent_run", table_name="tool_executions")
    op.drop_table("tool_executions")
    op.drop_index("ix_agent_runs_status_created", table_name="agent_runs")
    op.drop_table("agent_runs")
    op.drop_index("ix_support_tickets_status_created", table_name="support_tickets")
    op.drop_table("support_tickets")
    op.drop_index("ix_incidents_status_created", table_name="incidents")
    op.drop_table("incidents")
