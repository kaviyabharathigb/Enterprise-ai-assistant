import logging
from time import monotonic

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.models.operations import AIRequestEvent

logger = logging.getLogger(__name__)


def record_ai_request(session: Session, started_at: float, succeeded: bool) -> None:
    """Persist an aggregate request outcome without recording prompt content."""
    try:
        factory = sessionmaker(bind=session.get_bind(), expire_on_commit=False)
        with factory() as metrics_session:
            metrics_session.add(AIRequestEvent(
                outcome="success" if succeeded else "failure",
                latency_ms=max(0, int((monotonic() - started_at) * 1000)),
                model=get_settings().gemini_model[:120],
            ))
            metrics_session.commit()
    except Exception:
        logger.exception("AI request metric could not be persisted")
