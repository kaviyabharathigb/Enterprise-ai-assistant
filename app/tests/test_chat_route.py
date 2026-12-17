import unittest
from unittest.mock import patch
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from fastapi import HTTPException
from google.genai.errors import ServerError

from app.db.base import Base
from app.core.security import Principal
from app.models.conversation import Conversation, Message
from app.repositories.conversation_repository import conversation_repository
from app.routes.chat import chat
from app.schemas.chat import ChatRequest


class ChatRouteTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine(
            "sqlite+pysqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.session = Session(self.engine, expire_on_commit=False)
        self.principal = Principal(None, "local-development", "admin")
        self.rag_patch = patch("app.routes.chat.rag_service.search", return_value=[])
        self.mock_rag_search = self.rag_patch.start()
        self.addCleanup(self.rag_patch.stop)

    def tearDown(self) -> None:
        self.session.close()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    @patch("app.routes.chat.ai_service.generate_response", return_value="A helpful answer")
    def test_returns_typed_success_response(self, _generate_response: object) -> None:
        result = chat(ChatRequest(message="hello"), self.session, self.principal)
        self.assertTrue(result.success)
        self.assertEqual(result.reply, "A helpful answer")
        conversation = conversation_repository.get(self.session, result.conversation_id)
        self.assertIsNotNone(conversation)
        messages = conversation_repository.get_messages(self.session, result.conversation_id)
        self.assertEqual([(item.role, item.content) for item in messages], [
            ("user", "hello"),
            ("assistant", "A helpful answer"),
        ])
        self.assertEqual(messages[1].sources, [])

    @patch("app.routes.chat.ai_service.generate_response")
    def test_provider_overload_maps_to_retryable_503(self, generate_response: object) -> None:
        generate_response.side_effect = ServerError(
            503,
            {"error": {"message": "temporary overload", "status": "UNAVAILABLE"}},
        )
        with self.assertLogs("app.routes.chat", level="WARNING"):
            with self.assertRaises(HTTPException) as raised:
                chat(ChatRequest(message="hello"), self.session, self.principal)
        self.assertEqual(raised.exception.status_code, 503)
        self.assertEqual(self.session.query(Conversation).count(), 0)

    @patch("app.routes.chat.ai_service.generate_response", side_effect=RuntimeError("unexpected"))
    def test_unexpected_provider_error_is_safely_wrapped(self, _generate_response: object) -> None:
        with self.assertLogs("app.routes.chat", level="ERROR"):
            with self.assertRaises(HTTPException) as raised:
                chat(ChatRequest(message="hello"), self.session, self.principal)
        self.assertEqual(raised.exception.status_code, 502)
        self.assertNotIn("unexpected", str(raised.exception.detail))
        self.assertEqual(self.session.query(Conversation).count(), 0)

    @patch("app.routes.chat.ai_service.generate_response", return_value="Second answer")
    def test_follow_up_sends_saved_turns_as_model_context(self, generate_response: object) -> None:
        conversation = conversation_repository.create(self.session, "A saved chat")
        conversation_repository.add_exchange(
            self.session,
            conversation.id,
            user_content="First question",
            assistant_content="First answer",
        )
        result = chat(
            ChatRequest(message="Follow up", conversation_id=conversation.id),
            self.session,
            self.principal,
        )
        self.assertEqual(result.conversation_id, conversation.id)
        generate_response.assert_called_once_with(
            "Follow up",
            [("user", "First question"), ("assistant", "First answer")],
            [],
        )

    @patch("app.routes.chat.ai_service.generate_response", return_value="Answer with a citation [S1].")
    def test_retrieved_sources_are_sent_to_model_and_persisted(
        self,
        generate_response: object,
    ) -> None:
        from uuid import uuid4

        from app.services.rag_service import RetrievedSource

        source = RetrievedSource(
            document_id=uuid4(),
            filename="payment_runbook.md",
            chunk_index=0,
            excerpt="Retry 503 responses with exponential backoff.",
            similarity=0.91,
        )
        self.mock_rag_search.return_value = [source]
        result = chat(ChatRequest(message="Why did the API return 503?"), self.session, self.principal)
        generate_response.assert_called_once_with(
            "Why did the API return 503?",
            [],
            [("[S1] payment_runbook.md, chunk 1", source.excerpt)],
        )
        self.assertEqual(result.sources[0].filename, "payment_runbook.md")
        messages = conversation_repository.get_messages(self.session, result.conversation_id)
        self.assertEqual(messages[1].sources[0]["filename"], "payment_runbook.md")

    def test_unknown_conversation_id_returns_not_found(self) -> None:
        from uuid import uuid4

        with self.assertRaises(HTTPException) as raised:
            chat(ChatRequest(message="hello", conversation_id=uuid4()), self.session, self.principal)
        self.assertEqual(raised.exception.status_code, 404)

    def test_blank_message_is_rejected(self) -> None:
        from pydantic import ValidationError

        with self.assertRaises(ValidationError):
            ChatRequest(message="   ")


if __name__ == "__main__":
    unittest.main()
