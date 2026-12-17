import logging
import asyncio
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator
from uuid import UUID

from fastmcp import Client
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload, sessionmaker

from app.db.session import get_engine
from app.integrations.gemini.client import GeminiConfigurationError
from app.models.operations import AgentRun, Approval, AuditLog, Incident, Project, SupportTicket, ToolExecution
from app.services.ai_service import ai_service
from app.services.rag_service import rag_service

logger = logging.getLogger(__name__)


@contextmanager
def operations_session() -> Iterator[Session]:
    from app.core.config import get_settings

    database_url = get_settings().database_url
    if database_url is None or not database_url.get_secret_value().strip():
        raise RuntimeError("DATABASE_URL is not configured")
    factory = sessionmaker(bind=get_engine(database_url.get_secret_value()), expire_on_commit=False)
    session = factory()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def write_audit(session: Session, actor: str, action: str, entity_type: str, entity_id: str, details: dict[str, Any] | None = None) -> None:
    session.add(AuditLog(actor=actor[:200], action=action[:120], entity_type=entity_type[:120], entity_id=entity_id[:100], details=details or {}))


def check_api_health(service: str = "payments-api") -> dict[str, Any]:
    with operations_session() as session:
        statement = select(Incident).where(
            Incident.service == service,
            Incident.status.in_(["open", "investigating"]),
            Incident.severity.in_(["high", "critical"]),
        )
        active = session.scalars(statement).all()
        return {
            "service": service,
            "status": "degraded" if active else "healthy",
            "source": "synthetic incident feed; no live external probe is configured",
            "active_high_severity_incidents": len(active),
            "incident_ids": [str(item.id) for item in active],
        }


def get_recent_incidents(limit: int = 5) -> list[dict[str, Any]]:
    with operations_session() as session:
        rows = session.scalars(select(Incident).order_by(Incident.created_at.desc()).limit(max(1, min(limit, 20)))).all()
        return [{"id": str(row.id), "title": row.title, "service": row.service, "severity": row.severity,
                 "status": row.status, "endpoint": row.endpoint, "status_code": row.status_code,
                 "description": row.description, "created_at": row.created_at.isoformat()} for row in rows]


def search_internal_documents(query: str, limit: int = 4) -> list[dict[str, Any]]:
    if not query.strip() or len(query) > 2000:
        raise ValueError("Query must contain 1 to 2000 characters")
    with operations_session() as session:
        sources = rag_service.search(session, query, limit=max(1, min(limit, 10)))
        return [{"document_id": str(source.document_id), "filename": source.filename,
                 "chunk_index": source.chunk_index, "excerpt": source.excerpt,
                 "similarity": source.similarity} for source in sources]


def prepare_support_ticket(title: str, description: str, priority: str = "high", incident_id: str | None = None, agent_run_id: str | None = None) -> dict[str, Any]:
    if not title.strip() or len(title) > 240:
        raise ValueError("Ticket title must contain 1 to 240 characters")
    if not description.strip() or len(description) > 12000:
        raise ValueError("Ticket description must contain 1 to 12000 characters")
    if priority not in {"low", "medium", "high", "urgent"}:
        raise ValueError("Unsupported ticket priority")
    with operations_session() as session:
        incident_uuid = UUID(incident_id) if incident_id else None
        if incident_uuid and session.get(Incident, incident_uuid) is None:
            raise ValueError("Incident not found")
        run_uuid = UUID(agent_run_id) if agent_run_id else None
        payload = {"title": title[:240], "description": description[:12000], "priority": priority,
                   "incident_id": str(incident_uuid) if incident_uuid else None}
        approval = Approval(
            agent_run_id=run_uuid, action="create_support_ticket",
            reason="Create a support ticket based on the reviewed incident findings.",
            impact="Creates a new support ticket visible to the operations team.", payload=payload,
            status="pending",
        )
        session.add(approval)
        session.flush()
        write_audit(session, "agent", "approval_requested", "approval", str(approval.id), {"action": approval.action})
        session.commit()
        return {"approval_id": str(approval.id), "status": approval.status, "action": approval.action,
                "message": "Ticket creation is waiting for human approval."}


def get_ticket_details(ticket_id: str) -> dict[str, Any]:
    with operations_session() as session:
        ticket = session.get(SupportTicket, UUID(ticket_id))
        if ticket is None:
            raise ValueError("Support ticket not found")
        return {"id": str(ticket.id), "title": ticket.title, "description": ticket.description,
                "priority": ticket.priority, "status": ticket.status,
                "incident_id": str(ticket.incident_id) if ticket.incident_id else None,
                "created_at": ticket.created_at.isoformat()}


def get_project_status(project_name: str = "Payments reliability") -> dict[str, Any]:
    with operations_session() as session:
        project = session.scalar(select(Project).options(selectinload(Project.tasks)).where(Project.name == project_name))
        if project is None:
            raise ValueError("Project not found")
        return {"name": project.name, "status": project.status, "summary": project.summary,
                "tasks": [{"title": task.title, "status": task.status, "owner": task.owner} for task in project.tasks]}


def get_task_updates(project_name: str = "Payments reliability") -> list[dict[str, Any]]:
    return get_project_status(project_name)["tasks"]


def generate_incident_report(incident_id: str) -> dict[str, Any]:
    with operations_session() as session:
        incident = session.get(Incident, UUID(incident_id))
        if incident is None:
            raise ValueError("Incident not found")
        report = incident.report or (
            f"Incident: {incident.title}\nService: {incident.service}\nSeverity: {incident.severity}\n"
            f"Status: {incident.status}\nObserved facts: {'; '.join(incident.confirmed_facts)}\n"
            f"Unconfirmed hypotheses: {'; '.join(incident.hypotheses) or 'None recorded'}\n"
            f"Recommended checks: {'; '.join(incident.recommendations)}\n"
            "Recovery has not been confirmed by a live health check."
        )
        return {"incident_id": str(incident.id), "report": report, "confirmed_facts": incident.confirmed_facts,
                "hypotheses": incident.hypotheses, "recommendations": incident.recommendations}


MCP_TOOL_PLAN = [
    "check_api_health", "get_recent_incidents", "search_internal_documents", "prepare_support_ticket",
]


def _tool_result_payload(result: Any) -> Any:
    structured = getattr(result, "structured_content", None)
    if structured is not None:
        if isinstance(structured, dict) and set(structured) == {"result"}:
            return structured["result"]
        return structured
    text_parts = [item.text for item in getattr(result, "content", []) if hasattr(item, "text")]
    return {"text": "\n".join(text_parts)}


async def run_incident_agent(request: str, mcp_server: Any, owner_id: UUID | None = None, actor: str = "agent") -> dict[str, Any]:
    """Run a fixed, bounded tool plan using the MCP protocol, then gate ticket creation."""
    plan = [
        {"step": 1, "tool": "check_api_health", "purpose": "Check the synthetic service health feed."},
        {"step": 2, "tool": "get_recent_incidents", "purpose": "Find recent incidents for context."},
        {"step": 3, "tool": "search_internal_documents", "purpose": "Retrieve relevant internal runbooks."},
        {"step": 4, "tool": "prepare_support_ticket", "purpose": "Prepare a ticket proposal for human approval."},
    ]
    with operations_session() as session:
        run = AgentRun(request=request, status="running", plan=plan, owner_id=owner_id)
        session.add(run)
        session.flush()
        run_id = run.id
        write_audit(session, actor, "agent_run_started", "agent_run", str(run_id), {"plan_steps": len(plan)})
        session.commit()

    collected: dict[str, Any] = {}
    calls = [
        ("check_api_health", {"service": "payments-api"}),
        ("get_recent_incidents", {"limit": 5}),
        ("search_internal_documents", {"query": request, "limit": 4}),
    ]
    source_label = ""
    try:
        async with Client(mcp_server) as client:
            for name, arguments in calls:
                max_attempts = 2  # Retry read-only tools once; side-effecting tools are never retried.
                for attempt in range(1, max_attempts + 1):
                    started = datetime.now(timezone.utc)
                    try:
                        result = await asyncio.wait_for(client.call_tool(name, arguments), timeout=15)
                        payload = _tool_result_payload(result)
                        if getattr(result, "is_error", False):
                            raise RuntimeError(str(payload))
                        collected[name] = payload
                        status = "succeeded"
                        error = None
                    except Exception as exc:
                        payload = None
                        status = "failed"
                        error = type(exc).__name__
                        logger.warning("Agent MCP read tool %s attempt %s/%s failed (%s)", name, attempt, max_attempts, error)
                    duration = int((datetime.now(timezone.utc) - started).total_seconds() * 1000)
                    with operations_session() as session:
                        session.add(ToolExecution(agent_run_id=run_id, tool_name=name, arguments=arguments,
                                                  result=payload if isinstance(payload, dict) else {"value": payload},
                                                  status=status, error=error, duration_ms=duration))
                        session.commit()
                    if status == "succeeded":
                        break
                if status == "failed":
                    raise RuntimeError(f"MCP tool '{name}' failed after {max_attempts} attempts")

            incidents = collected.get("get_recent_incidents", [])
            matching = next((item for item in incidents if item.get("service") == "payments-api"), None)
            incident_id = matching.get("id") if matching else None
            documents = collected.get("search_internal_documents", [])
            source_label = ", ".join(sorted({item.get("filename", "") for item in documents if item.get("filename")}))
            ticket_description = (
                f"Agent-prepared support request from: {request}\n\n"
                f"Service health evidence: {collected['check_api_health']}\n"
                f"Recent incident evidence: {matching or 'No matching synthetic incident found.'}\n"
                f"Relevant documentation: {source_label or 'No matching source document found.'}\n\n"
                "Findings are observations from synthetic records; root cause and recovery remain unverified."
            )
            started = datetime.now(timezone.utc)
            result = await asyncio.wait_for(client.call_tool(
                "prepare_support_ticket",
                {"title": "Investigate payment API failures", "description": ticket_description,
                 "priority": "high", "incident_id": incident_id, "agent_run_id": str(run_id)},
            ), timeout=15)
            payload = _tool_result_payload(result)
            if getattr(result, "is_error", False):
                raise RuntimeError(str(payload))
            collected["prepare_support_ticket"] = payload
            with operations_session() as session:
                session.add(ToolExecution(agent_run_id=run_id, tool_name="prepare_support_ticket",
                                          arguments={"incident_id": incident_id, "priority": "high"},
                                          result=payload if isinstance(payload, dict) else {"value": payload},
                                          status="succeeded", duration_ms=int((datetime.now(timezone.utc)-started).total_seconds()*1000)))
                session.commit()

        summary = (
            "Summarize this incident investigation for an operations user. Separate observed facts from unconfirmed hypotheses, cite only the supplied internal sources using [S1] labels, and say recovery is unverified. Do not claim any action was executed.\n\n"
            f"User request: {request}\n\nEvidence JSON:\n{collected}"
        )
        references = [(f"[S{i}] {item['filename']}", item["excerpt"]) for i, item in enumerate(collected.get("search_internal_documents", []), start=1)]
        try:
            report = ai_service.generate_response(summary, references=references)
        except Exception as exc:
            report = "Evidence collection completed, but AI synthesis failed. Review the tool results and logs before acting."
            logger.warning("Agent AI synthesis failed (%s)", type(exc).__name__)

        output = {"report": report, "evidence": collected, "pending_approval_id": collected.get("prepare_support_ticket", {}).get("approval_id")}
        with operations_session() as session:
            run = session.get(AgentRun, run_id)
            run.status = "awaiting_approval"
            run.result = output
            run.finished_at = datetime.now(timezone.utc)
            write_audit(session, actor, "agent_run_completed", "agent_run", str(run_id), {"status": run.status, "pending_approval_id": output["pending_approval_id"]})
            session.commit()
        return {"id": str(run_id), "request": request, "status": "awaiting_approval", "plan": plan, "result": output}
    except Exception as exc:
        with operations_session() as session:
            run = session.get(AgentRun, run_id)
            if run:
                run.status = "failed"
                run.error = type(exc).__name__
                run.finished_at = datetime.now(timezone.utc)
                write_audit(session, actor, "agent_run_failed", "agent_run", str(run_id), {"error_type": type(exc).__name__})
                session.commit()
        raise
