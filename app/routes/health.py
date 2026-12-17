from fastapi import APIRouter, HTTPException
from datetime import datetime, timezone
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.db.session import get_engine
from app.integrations.vector.store import vector_store

router = APIRouter(prefix="/api/v1", tags=["Health"])


@router.get("/health")
def health_check() -> dict[str, str]:
    return {
        "status": "healthy",
        "application": "KAIRA",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/health/ready")
def readiness_check() -> dict[str, object]:
    """Report readiness of PostgreSQL and the configured vector index."""
    settings = get_settings()
    database_ready = False
    vector_ready = False
    if settings.database_url is not None:
        try:
            engine = get_engine(settings.database_url.get_secret_value())
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
            database_ready = True
            with sessionmaker(bind=engine)() as session:
                vector_store.count(session)
            vector_ready = True
        except Exception:
            pass
    result = {"status": "ready" if database_ready and vector_ready else "not_ready",
              "dependencies": {"postgresql": "healthy" if database_ready else "unavailable",
                               settings.vector_backend: "healthy" if vector_ready else "unavailable"},
              "timestamp": datetime.now(timezone.utc).isoformat()}
    if not database_ready or not vector_ready:
        raise HTTPException(status_code=503, detail=result)
    return result
