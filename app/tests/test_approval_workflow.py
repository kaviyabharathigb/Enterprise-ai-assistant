import unittest
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.core.security import Principal
from app.models.operations import Approval, AuditLog, Incident, SupportTicket
from app.routes.operations import approve_action, reject_action
from app.schemas.mcp import ApprovalDecision


class ApprovalWorkflowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite+pysqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.session_factory = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.session = self.session_factory()
        self.incident = Incident(title="Synthetic payment incident", service="payments-api", severity="high",
                                 status="open", description="Synthetic test incident")
        self.session.add(self.incident)
        self.session.flush()

    def tearDown(self) -> None:
        self.session.close()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def _approval(self, action: str = "create_support_ticket") -> Approval:
        approval = Approval(action=action, reason="Test reason", impact="Creates one test ticket",
                            payload={"title": "Investigate test incident", "description": "Synthetic details",
                                     "priority": "high", "incident_id": str(self.incident.id)}, status="pending")
        self.session.add(approval)
        self.session.commit()
        return approval

    def test_approved_ticket_executes_once_and_writes_audit(self) -> None:
        approval = self._approval()
        result = approve_action(approval.id, ApprovalDecision(), self.session, Principal(None, "test-operator", "admin"))
        self.assertEqual(result.status, "executed")
        ticket_id = UUID(result.result["ticket_id"])
        self.assertEqual(self.session.scalar(select(SupportTicket).where(SupportTicket.id == ticket_id)).status, "open")
        self.assertEqual(len(self.session.scalars(select(AuditLog)).all()), 2)
        with self.assertRaises(HTTPException) as raised:
            approve_action(approval.id, ApprovalDecision(), self.session, Principal(None, "test-operator", "admin"))
        self.assertEqual(raised.exception.status_code, 409)
        self.assertEqual(len(self.session.scalars(select(SupportTicket)).all()), 1)

    def test_rejection_never_creates_ticket(self) -> None:
        approval = self._approval()
        result = reject_action(approval.id, ApprovalDecision(), self.session, Principal(None, "test-operator", "admin"))
        self.assertEqual(result.status, "rejected")
        self.assertEqual(self.session.scalars(select(SupportTicket)).all(), [])
        self.assertEqual(len(self.session.scalars(select(AuditLog)).all()), 1)

    def test_unknown_action_cannot_be_approved(self) -> None:
        approval = self._approval(action="arbitrary_operation")
        with self.assertRaises(HTTPException) as raised:
            approve_action(approval.id, ApprovalDecision(), self.session, Principal(None, "test-operator", "admin"))
        self.assertEqual(raised.exception.status_code, 422)
        self.assertEqual(self.session.scalars(select(SupportTicket)).all(), [])
