import unittest
from uuid import uuid4

from fastapi import HTTPException
from pydantic import SecretStr
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.core.security import Principal, create_access_token, decode_access_token, hash_password, require_admin, verify_password
from app.db.base import Base
from app.models.conversation import Conversation
from app.models.user import User
from app.repositories.conversation_repository import conversation_repository


class SecurityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite+pysqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.session = Session(self.engine, expire_on_commit=False)

    def tearDown(self) -> None:
        self.session.close()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def test_scrypt_password_hash_verifies_and_rejects_wrong_password(self) -> None:
        encoded = hash_password("safe-demo-passphrase-456")
        self.assertTrue(verify_password("safe-demo-passphrase-456", encoded))
        self.assertFalse(verify_password("wrong-password", encoded))
        with self.assertRaises(ValueError):
            hash_password("short")

    def test_jwt_contains_subject_and_rejects_tampering(self) -> None:
        from unittest.mock import patch

        settings = Settings(auth_required=True, jwt_secret_key=SecretStr("local-test-secret-that-is-at-least-32-bytes"))
        user_id = uuid4()
        with patch("app.core.security.get_settings", return_value=settings):
            token, _expires = create_access_token(user_id, "demo@example.test", "user")
            claims = decode_access_token(token)
            self.assertEqual(claims["sub"], str(user_id))
            with self.assertRaises(HTTPException):
                decode_access_token(token + "x")

    def test_conversation_reads_are_scoped_to_owner(self) -> None:
        user_one = User(email="one@example.test", password_hash="unused", role="user")
        user_two = User(email="two@example.test", password_hash="unused", role="user")
        self.session.add_all([user_one, user_two])
        self.session.flush()
        conversation = conversation_repository.create(self.session, "private chat", owner_id=user_one.id)
        self.assertIsNotNone(conversation_repository.get(self.session, conversation.id, user_one.id, is_admin=False))
        self.assertIsNone(conversation_repository.get(self.session, conversation.id, user_two.id, is_admin=False))
        self.assertIsNotNone(conversation_repository.get(self.session, conversation.id, is_admin=True))

    def test_standard_user_cannot_pass_admin_gate(self) -> None:
        with self.assertRaises(HTTPException) as raised:
            require_admin(Principal(uuid4(), "user@example.test", "user"))
        self.assertEqual(raised.exception.status_code, 403)


if __name__ == "__main__":
    unittest.main()
