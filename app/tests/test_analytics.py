import unittest
from datetime import datetime, timezone
from unittest.mock import patch
from uuid import uuid4

from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.security import Principal
from app.db.base import Base
from app.models.operations import AIRequestEvent, AgentRun, ToolExecution
from app.routes.operations import analytics_overview, analytics_timeseries
from app.services.evaluation_service import evaluate_retrieval


class AnalyticsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite+pysqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.session = Session(self.engine, expire_on_commit=False)
        self.admin = Principal(None, "admin@example.test", "admin")

    def tearDown(self) -> None:
        self.session.close()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def test_overview_and_timeseries_use_persisted_events(self) -> None:
        now = datetime.now(timezone.utc)
        run = AgentRun(request="test run", status="complete", plan=[])
        self.session.add(run)
        self.session.flush()
        self.session.add_all([
            AIRequestEvent(outcome="success", latency_ms=100, model="test-model", created_at=now),
            AIRequestEvent(outcome="failure", latency_ms=300, model="test-model", created_at=now),
            ToolExecution(agent_run_id=run.id, tool_name="test_tool", arguments={}, result={}, status="succeeded", duration_ms=20, created_at=now),
        ])
        self.session.commit()
        overview = analytics_overview(self.session, self.admin)
        self.assertEqual(overview.total_ai_requests, 2)
        self.assertEqual(overview.successful_ai_requests, 1)
        self.assertEqual(overview.failed_ai_requests, 1)
        self.assertEqual(overview.average_tool_duration_ms, 20)
        series = analytics_timeseries(7, self.session, self.admin)
        self.assertEqual(len(series["requests"]), 7)
        today = datetime.now(timezone.utc).date().isoformat()
        day = next(item for item in series["requests"] if item["date"] == today)
        self.assertEqual(day["success"], 1)
        self.assertEqual(day["failure"], 1)
        self.assertEqual(series["tool_calls"][-1]["succeeded"], 1)

    def test_retrieval_evaluation_reports_synthetic_dataset_metrics(self) -> None:
        with patch("app.services.evaluation_service.rag_service.search", return_value=[]) as search:
            result = evaluate_retrieval(self.session, limit=3)
        self.assertEqual(result["case_count"], 3)
        self.assertEqual(result["precision_at_k"], 0)
        self.assertEqual(result["recall_at_k"], 0)
        self.assertEqual(search.call_count, 3)
        self.assertIn("human review", result["limitations"])


if __name__ == "__main__":
    unittest.main()
