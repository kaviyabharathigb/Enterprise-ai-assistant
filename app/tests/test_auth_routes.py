import unittest
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.core.security import Principal
from app.db.base import Base
from app.models.user import User
from app.routes.auth import list_users


class AuthRouteTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine(
            "sqlite+pysqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.session = Session(self.engine, expire_on_commit=False)

    def tearDown(self) -> None:
        self.session.close()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def test_admin_can_list_users_as_pydantic_responses(self) -> None:
        admin = User(email="admin@example.test", password_hash="private-hash", role="admin")
        self.session.add(admin)
        self.session.commit()

        with patch("app.routes.auth.get_settings", return_value=Settings(auth_required=True)):
            users = list_users(Principal(admin.id, admin.email, admin.role), self.session)

        self.assertEqual(len(users), 1)
        self.assertEqual(users[0].email, admin.email)
        self.assertEqual(users[0].role, "admin")
        self.assertFalse(hasattr(users[0], "password_hash"))


if __name__ == "__main__":
    unittest.main()
