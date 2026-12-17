import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings
from app.core.logging_config import configure_logging
from app.core.middleware import RequestRateLimitMiddleware, SecurityHeadersMiddleware
from app.db.session import DatabaseNotConfiguredError
from app.routes.chat import router as chat_router
from app.routes.auth import router as auth_router
from app.routes.conversations import router as conversations_router
from app.routes.documents import router as documents_router
from app.routes.health import router as health_router
from app.routes.incidents import router as incidents_router
from app.routes.operations import router as operations_router

settings = get_settings()
configure_logging(settings.log_level)
logger = logging.getLogger(__name__)

app = FastAPI(
    title=settings.app_name,
    description="KAIRA is intelligent technology that simplifies complex work.",
    version="1.0.0",
    docs_url=None if settings.app_env.strip().lower() == "production" else "/docs",
    redoc_url=None if settings.app_env.strip().lower() == "production" else "/redoc",
    openapi_url=None if settings.app_env.strip().lower() == "production" else "/openapi.json",
)
app.add_middleware(SecurityHeadersMiddleware, enable_hsts=settings.app_env.strip().lower() == "production")
app.add_middleware(RequestRateLimitMiddleware, limit=120, window_seconds=60, login_limit=10)
cors_origins_value = settings.cors_allowed_origins.strip()
if not cors_origins_value and settings.app_env.strip().lower() == "production":
    cors_origins_value = (
        "https://enterprise-ai-assistant-e8b4f.web.app,"
        "https://enterprise-ai-assistant-e8b4f.firebaseapp.com"
    )
cors_origins = [origin.strip() for origin in cors_origins_value.split(",") if origin.strip()]
if cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )
app.include_router(health_router)
app.include_router(auth_router)
app.include_router(chat_router)
app.include_router(conversations_router)
app.include_router(documents_router)
app.include_router(incidents_router)
app.include_router(operations_router)


@app.exception_handler(DatabaseNotConfiguredError)
async def database_not_configured_handler(
    _request: Request,
    _exc: DatabaseNotConfiguredError,
) -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content={
            "detail": "Database is not configured. Set DATABASE_URL in the local environment."
        },
    )


@app.exception_handler(SQLAlchemyError)
async def database_error_handler(_request: Request, exc: SQLAlchemyError) -> JSONResponse:
    logger.error("Database operation failed (%s)", type(exc).__name__)
    return JSONResponse(
        status_code=503,
        content={"detail": "Database is temporarily unavailable. Check server configuration."},
    )


@app.get("/")
def home() -> dict[str, object]:
    return {
        "success": True,
        "message": f"{settings.app_name} is running",
    }
