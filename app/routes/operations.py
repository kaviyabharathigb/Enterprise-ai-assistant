import logging
from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastmcp import Client
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.security import Principal, get_current_principal, require_admin
from app.db.session import get_db_session
from app.integrations.mcp.server import mcp
from app.models.operations import AIRequestEvent, AgentRun, Approval, AuditLog, Incident, SupportTicket, ToolExecution
from app.schemas.mcp import ApprovalDecision, MCPToolCallRequest
from app.schemas.operations import AgentRunRead, AgentRunRequest, AnalyticsOverview, ApprovalRead, TicketRead
from app.services.operations_service import operations_session, run_incident_agent, write_audit
from app.services.evaluation_service import evaluate_retrieval

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1", tags=["Operations"], dependencies=[Depends(get_current_principal)])


@router.get("/mcp/tools")
async def list_mcp_tools() -> dict:
    """Discover the tools through a real MCP client/server protocol session."""
    try:
        async with Client(mcp) as client:
            tools = await client.list_tools()
        return {"tools": [tool.model_dump(mode="json") for tool in tools]}
    except Exception as exc:
        logger.exception("MCP tool discovery failed")
        raise HTTPException(status_code=503, detail="MCP server is temporarily unavailable") from exc


@router.post("/mcp/call")
async def call_mcp_tool(request: MCPToolCallRequest) -> dict:
    """Run a discovered MCP tool over MCP protocol; side effects can only prepare approvals."""
    try:
        async with Client(mcp) as client:
            result = await client.call_tool(request.name, request.arguments)
        if getattr(result, "is_error", False):
            raise HTTPException(status_code=422, detail="MCP tool rejected the request")
        structured = getattr(result, "structured_content", None)
        if structured is not None:
            return {"result": structured}
        return {"result": [item.text for item in getattr(result, "content", []) if hasattr(item, "text")]}
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("MCP tool call failed (%s)", request.name)
        raise HTTPException(status_code=422, detail="MCP tool call failed. Verify its input and server status.") from exc


@router.post("/agents/run", response_model=AgentRunRead, status_code=202)
async def run_agent(request: AgentRunRequest, principal: Principal = Depends(get_current_principal)) -> AgentRunRead:
    try:
        result = await run_incident_agent(request.request, mcp, owner_id=principal.user_id, actor=principal.email)
        run_id = UUID(result["id"])
        with operations_session() as session:
            run = session.scalar(select(AgentRun).options(selectinload(AgentRun.tool_executions)).where(AgentRun.id == run_id))
            return _agent_read(run)
    except Exception as exc:
        logger.exception("Incident agent run failed")
        raise HTTPException(status_code=503, detail="Agent workflow failed safely. Review server logs and retry.") from exc


@router.get("/agents/{run_id}", response_model=AgentRunRead)
def get_agent_run(run_id: UUID, session: Session = Depends(get_db_session), principal: Principal = Depends(get_current_principal)) -> AgentRunRead:
    statement = select(AgentRun).options(selectinload(AgentRun.tool_executions)).where(AgentRun.id == run_id)
    if principal.role != "admin":
        statement = statement.where(AgentRun.owner_id == principal.user_id)
    run = session.scalar(statement)
    if run is None:
        raise HTTPException(status_code=404, detail="Agent run not found")
    return _agent_read(run)


def _agent_read(run: AgentRun) -> AgentRunRead:
    return AgentRunRead(
        id=run.id, request=run.request, status=run.status, plan=run.plan, result=run.result,
        error=run.error, created_at=run.created_at, finished_at=run.finished_at,
        tool_executions=[{"id": str(item.id), "tool_name": item.tool_name, "arguments": item.arguments,
                          "result": item.result, "status": item.status, "error": item.error,
                          "duration_ms": item.duration_ms, "created_at": item.created_at.isoformat()}
                         for item in run.tool_executions],
    )


@router.get("/approvals", response_model=list[ApprovalRead])
def list_approvals(status: str | None = Query(default=None, pattern="^(pending|approved|rejected|executed|failed)$"),
                   limit: int = Query(default=100, ge=1, le=500), session: Session = Depends(get_db_session)) -> list[ApprovalRead]:
    statement = select(Approval).order_by(Approval.created_at.desc()).limit(limit)
    if status:
        statement = statement.where(Approval.status == status)
    return [ApprovalRead.model_validate(item, from_attributes=True) for item in session.scalars(statement)]


@router.post("/approvals/{approval_id}/approve", response_model=ApprovalRead)
def approve_action(approval_id: UUID, decision: ApprovalDecision, session: Session = Depends(get_db_session), principal: Principal = Depends(get_current_principal)) -> ApprovalRead:
    require_admin(principal)
    approval = session.scalar(select(Approval).where(Approval.id == approval_id).with_for_update())
    if approval is None:
        raise HTTPException(status_code=404, detail="Approval not found")
    if approval.status != "pending":
        raise HTTPException(status_code=409, detail=f"Approval is already {approval.status}")
    if approval.action != "create_support_ticket":
        raise HTTPException(status_code=422, detail="This approval action is not supported")
    try:
        data = approval.payload
        incident_id = UUID(data["incident_id"]) if data.get("incident_id") else None
        if incident_id and session.get(Incident, incident_id) is None:
            raise ValueError("The referenced incident no longer exists")
        ticket = SupportTicket(title=data["title"], description=data["description"],
                               priority=data["priority"], incident_id=incident_id, status="open")
        session.add(ticket)
        session.flush()
        approval.status = "executed"
        approval.reviewed_by = principal.email
        approval.reviewed_at = datetime.now(timezone.utc)
        approval.result = {"ticket_id": str(ticket.id), "status": ticket.status}
        write_audit(session, principal.email, "approval_executed", "approval", str(approval.id), approval.result)
        write_audit(session, principal.email, "support_ticket_created", "support_ticket", str(ticket.id), {"approval_id": str(approval.id)})
        session.commit()
        session.refresh(approval)
        return ApprovalRead.model_validate(approval, from_attributes=True)
    except HTTPException:
        raise
    except Exception as exc:
        session.rollback()
        logger.exception("Approved action execution failed")
        raise HTTPException(status_code=503, detail="The approved action could not be executed") from exc


@router.post("/approvals/{approval_id}/reject", response_model=ApprovalRead)
def reject_action(approval_id: UUID, decision: ApprovalDecision, session: Session = Depends(get_db_session), principal: Principal = Depends(get_current_principal)) -> ApprovalRead:
    require_admin(principal)
    # This action is gated below in the endpoint dependencies.
    approval = session.scalar(select(Approval).where(Approval.id == approval_id).with_for_update())
    if approval is None:
        raise HTTPException(status_code=404, detail="Approval not found")
    if approval.status != "pending":
        raise HTTPException(status_code=409, detail=f"Approval is already {approval.status}")
    approval.status = "rejected"
    approval.reviewed_by = principal.email
    approval.reviewed_at = datetime.now(timezone.utc)
    write_audit(session, principal.email, "approval_rejected", "approval", str(approval.id), {"action": approval.action})
    session.commit()
    session.refresh(approval)
    return ApprovalRead.model_validate(approval, from_attributes=True)


@router.get("/tickets", response_model=list[TicketRead])
def list_tickets(limit: int = Query(default=100, ge=1, le=500), session: Session = Depends(get_db_session)) -> list[TicketRead]:
    rows = session.scalars(select(SupportTicket).order_by(SupportTicket.created_at.desc()).limit(limit)).all()
    return [TicketRead.model_validate(row) for row in rows]


@router.get("/analytics/overview", response_model=AnalyticsOverview)
def analytics_overview(session: Session = Depends(get_db_session), principal: Principal = Depends(get_current_principal)) -> AnalyticsOverview:
    require_admin(principal)
    total = session.scalar(select(func.count(AIRequestEvent.id))) or 0
    successful = session.scalar(select(func.count(AIRequestEvent.id)).where(AIRequestEvent.outcome == "success")) or 0
    failed = session.scalar(select(func.count(AIRequestEvent.id)).where(AIRequestEvent.outcome == "failure")) or 0
    open_incidents = session.scalar(select(func.count(Incident.id)).where(Incident.status.in_(["open", "investigating"]))) or 0
    pending = session.scalar(select(func.count(Approval.id)).where(Approval.status == "pending")) or 0
    tickets = session.scalar(select(func.count(SupportTicket.id))) or 0
    tool_count = session.scalar(select(func.count(ToolExecution.id))) or 0
    tool_success = session.scalar(select(func.count(ToolExecution.id)).where(ToolExecution.status == "succeeded")) or 0
    avg_duration = session.scalar(select(func.avg(ToolExecution.duration_ms))) or 0
    return AnalyticsOverview(
        total_ai_requests=total, successful_ai_requests=successful, failed_ai_requests=failed,
        open_incidents=open_incidents, pending_approvals=pending, tickets_created=tickets,
        tool_success_rate=(tool_success / tool_count) if tool_count else 0,
        average_tool_duration_ms=float(avg_duration),
    )


@router.get("/analytics/timeseries")
def analytics_timeseries(days: int = Query(default=14, ge=7, le=90), session: Session = Depends(get_db_session), principal: Principal = Depends(get_current_principal)) -> dict:
    require_admin(principal)
    today = datetime.now(timezone.utc).date()
    first_day = today - timedelta(days=days - 1)
    start = datetime.combine(first_day, datetime.min.time(), tzinfo=timezone.utc)
    request_rows = session.execute(
        select(func.date(AIRequestEvent.created_at).label("day"), AIRequestEvent.outcome,
               func.count(AIRequestEvent.id).label("count"), func.avg(AIRequestEvent.latency_ms).label("latency"))
        .where(AIRequestEvent.created_at >= start)
        .group_by(func.date(AIRequestEvent.created_at), AIRequestEvent.outcome)
    ).all()
    tool_rows = session.execute(
        select(func.date(ToolExecution.created_at).label("day"), ToolExecution.status,
               func.count(ToolExecution.id).label("count"), func.avg(ToolExecution.duration_ms).label("duration"))
        .where(ToolExecution.created_at >= start)
        .group_by(func.date(ToolExecution.created_at), ToolExecution.status)
    ).all()
    requests = { (today - timedelta(days=offset)).isoformat(): {"success": 0, "failure": 0, "average_latency_ms": 0.0, "latency_total": 0.0, "latency_count": 0} for offset in reversed(range(days)) }
    tool_calls = {day: {"succeeded": 0, "failed": 0, "average_duration_ms": 0.0, "duration_total": 0.0, "duration_count": 0} for day in requests}
    for row in request_rows:
        key = str(row.day)[:10]
        if key not in requests:
            continue
        requests[key][row.outcome] = int(row.count)
        if row.latency is not None:
            requests[key]["latency_total"] += float(row.latency) * int(row.count)
            requests[key]["latency_count"] += int(row.count)
    for row in tool_rows:
        key = str(row.day)[:10]
        if key not in tool_calls:
            continue
        tool_calls[key][row.status] = int(row.count)
        if row.duration is not None:
            tool_calls[key]["duration_total"] += float(row.duration) * int(row.count)
            tool_calls[key]["duration_count"] += int(row.count)
    request_series = []
    tool_series = []
    for day in requests:
        request = requests[day]
        latency_count = request.pop("latency_count")
        latency_total = request.pop("latency_total")
        request["average_latency_ms"] = latency_total / latency_count if latency_count else 0.0
        request_series.append({"date": day, **request})
        tool = tool_calls[day]
        duration_count = tool.pop("duration_count")
        duration_total = tool.pop("duration_total")
        tool["average_duration_ms"] = duration_total / duration_count if duration_count else 0.0
        tool_series.append({"date": day, **tool})
    return {"days": days, "requests": request_series, "tool_calls": tool_series}


@router.post("/analytics/evaluate")
def run_retrieval_evaluation(k: int = Query(default=4, ge=1, le=10), session: Session = Depends(get_db_session), principal: Principal = Depends(get_current_principal)) -> dict:
    require_admin(principal)
    try:
        return evaluate_retrieval(session, limit=k)
    except Exception as exc:
        logger.exception("Retrieval evaluation failed")
        raise HTTPException(status_code=503, detail="Retrieval evaluation could not complete") from exc


@router.get("/audit")
def list_audit_logs(limit: int = Query(default=100, ge=1, le=500), session: Session = Depends(get_db_session), principal: Principal = Depends(get_current_principal)) -> list[dict]:
    require_admin(principal)
    rows = session.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)).all()
    return [{"id": str(row.id), "actor": row.actor, "action": row.action,
             "entity_type": row.entity_type, "entity_id": row.entity_id,
             "details": row.details, "created_at": row.created_at.isoformat()} for row in rows]
