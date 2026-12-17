import unittest
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.core.security import Principal
from app.repositories.conversation_repository import conversation_repository
from app.routes.conversations import (
    create_conversation,
    delete_conversation,
    get_conversation,
    list_conversations,
)
from app.schemas.conversation import ConversationCreate


class ConversationRouteTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine(
            "sqlite+pysqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.session = Session(self.engine, expire_on_commit=False)
        self.principal = Principal(None, "local-development", "admin")

    def tearDown(self) -> None:
        self.session.close()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def test_create_list_read_and_delete_conversation(self) -> None:
        created = create_conversation(ConversationCreate(title="Payment incident"), self.session, self.principal)
        conversation_repository.add_exchange(
            self.session,
            created.id,
            user_content="What failed?",
            assistant_content="The upstream returned 503.",
        )

        listed = list_conversations(limit=30, session=self.session, principal=self.principal)
        detail = get_conversation(created.id, self.session, self.principal)
        self.assertEqual(len(listed), 1)
        self.assertEqual(detail.title, "Payment incident")
        self.assertEqual([message.content for message in detail.messages], [
            "What failed?",
            "The upstream returned 503.",
        ])

        delete_conversation(created.id, self.session, self.principal)
        with self.assertRaises(HTTPException) as raised:
            get_conversation(created.id, self.session, self.principal)
        self.assertEqual(raised.exception.status_code, 404)

    def test_missing_conversation_returns_not_found(self) -> None:
        with self.assertRaises(HTTPException) as raised:
            get_conversation(uuid4(), self.session, self.principal)
        self.assertEqual(raised.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
