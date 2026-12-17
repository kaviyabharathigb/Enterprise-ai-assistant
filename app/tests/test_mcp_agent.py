from contextlib import contextmanager
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch
from uuid import UUID, uuid4

from fastmcp import Client, FastMCP
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.integrations.mcp import server as operations_mcp
from app.models.operations import AgentRun, ToolExecution
from app.services import operations_service


class MCPProtocolTests(IsolatedAsyncioTestCase):
    async def test_real_client_discovers_and_calls_mcp_tool(self) -> None:
        with patch.object(operations_mcp, "op_check_api_health", return_value={"service": "payments-api", "status": "degraded"}):
            async with Client(operations_mcp.mcp) as client:
                tools = await client.list_tools()
                names = {tool.name for tool in tools}
                self.assertIn("check_api_health", names)
                self.assertIn("prepare_support_ticket", names)
                result = await client.call_tool("check_api_health", {"service": "payments-api"})
        self.assertFalse(result.is_error)
        self.assertEqual(result.structured_content["status"], "degraded")

    async def test_bounded_agent_uses_mcp_protocol_and_records_tools(self) -> None:
        engine = create_engine("sqlite+pysqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(engine)
        factory = sessionmaker(bind=engine, expire_on_commit=False)

        @contextmanager
        def test_session():
            session = factory()
            try:
                yield session
            finally:
                session.close()

        server = FastMCP("Agent test server")

        @server.tool
        def check_api_health(service: str = "payments-api") -> dict:
            return {"service": service, "status": "degraded"}

        @server.tool
        def get_recent_incidents(limit: int = 5) -> list[dict]:
            return [{"id": str(uuid4()), "service": "payments-api", "title": "Synthetic 503", "severity": "high"}]

        @server.tool
        def search_internal_documents(query: str, limit: int = 4) -> list[dict]:
            return [{"filename": "payments.md", "excerpt": "Retry only idempotent operations.", "similarity": 0.8}]

        @server.tool
        def prepare_support_ticket(title: str, description: str, priority: str = "high", incident_id: str | None = None, agent_run_id: str | None = None) -> dict:
            return {"approval_id": str(uuid4()), "status": "pending"}

        with patch("app.services.operations_service.operations_session", test_session), patch.object(
            operations_service.ai_service, "generate_response", return_value="Observed synthetic degradation. Recovery is unverified. [S1]"
        ):
            result = await operations_service.run_incident_agent(
                "Investigate recent payment API failures and prepare a support ticket.", server
            )

        with factory() as session:
            run = session.get(AgentRun, UUID(result["id"]))
            executions = session.scalars(select(ToolExecution).where(ToolExecution.agent_run_id == run.id)).all()
            self.assertEqual(run.status, "awaiting_approval")
            self.assertEqual(len(executions), 4)
            self.assertTrue(all(item.status == "succeeded" for item in executions))
            self.assertTrue(run.result["pending_approval_id"])
        engine.dispose()
