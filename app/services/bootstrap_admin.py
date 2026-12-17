import logging

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.session import get_engine
from app.models.user import User

logger = logging.getLogger(__name__)


def main() -> None:
    settings = get_settings()
    if settings.database_url is None:
        raise SystemExit("Set DATABASE_URL before creating the initial administrator.")
    if not settings.auth_required:
        raise SystemExit("Set AUTH_REQUIRED=true before creating the initial administrator.")
    email = (settings.bootstrap_admin_email or "").strip().lower()
    password = settings.bootstrap_admin_password
    if not email or password is None:
        raise SystemExit("Set BOOTSTRAP_ADMIN_EMAIL and BOOTSTRAP_ADMIN_PASSWORD in the private environment.")
    if len(password.get_secret_value()) < 12:
        raise SystemExit("BOOTSTRAP_ADMIN_PASSWORD must contain at least 12 characters.")
    engine = get_engine(settings.database_url.get_secret_value())
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as session:
        existing = session.scalar(select(User).where(User.email == email))
        if existing:
            raise SystemExit("That administrator account already exists; it was left unchanged.")
        session.add(User(email=email, password_hash=hash_password(password.get_secret_value()), role="admin"))
        session.commit()
    logger.info("Initial administrator created for %s", email)


if __name__ == "__main__":
    main()
