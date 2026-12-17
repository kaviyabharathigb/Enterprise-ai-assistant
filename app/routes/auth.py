import logging
import re
from uuid import UUID
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import Principal, create_access_token, get_current_principal, hash_password, require_admin, verify_password
from app.db.session import get_db_session
from app.models.operations import AuditLog
from app.models.user import User
from app.schemas.auth import LoginRequest, PrincipalRead, TokenResponse, UserCreate, UserRead, UserUpdate

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])


@router.get("/status")
def auth_status() -> dict[str, bool]:
    return {"required": get_settings().auth_required}


@router.post("/login", response_model=TokenResponse)
def login(request: LoginRequest, session: Session = Depends(get_db_session)) -> TokenResponse:
    normalized_email = request.email.strip().lower()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", normalized_email):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    user = session.scalar(select(User).where(User.email == normalized_email))
    if user is None or not user.is_active or not verify_password(request.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password", headers={"WWW-Authenticate": "Bearer"})
    try:
        token, expires = create_access_token(user.id, user.email, user.role)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail="Authentication is not configured") from exc
    session.add(AuditLog(actor=user.email, action="login_succeeded", entity_type="user", entity_id=str(user.id), details={}))
    session.commit()
    return TokenResponse(access_token=token, expires_at=expires)


@router.get("/me", response_model=PrincipalRead)
def current_user(principal: Principal = Depends(get_current_principal)) -> PrincipalRead:
    return PrincipalRead(id=principal.user_id, email=principal.email, role=principal.role,
                         auth_required=get_settings().auth_required)


@router.get("/users", response_model=list[UserRead])
def list_users(principal: Principal = Depends(get_current_principal), session: Session = Depends(get_db_session)) -> list[UserRead]:
    require_admin(principal)
    if not get_settings().auth_required:
        raise HTTPException(status_code=409, detail="Enable authentication before managing users")
    users = session.scalars(select(User).order_by(User.created_at)).all()
    return [UserRead.model_validate(user) for user in users]


@router.post("/users", response_model=UserRead, status_code=201)
def create_user(request: UserCreate, principal: Principal = Depends(get_current_principal), session: Session = Depends(get_db_session)) -> UserRead:
    require_admin(principal)
    if not get_settings().auth_required:
        raise HTTPException(status_code=409, detail="Enable authentication before managing users")
    normalized_email = request.email.strip().lower()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", normalized_email):
        raise HTTPException(status_code=422, detail="A valid email address is required")
    user = User(email=normalized_email, password_hash=hash_password(request.password), role=request.role)
    session.add(user)
    try:
        session.commit()
        session.refresh(user)
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail="An account with this email already exists") from exc
    session.add(AuditLog(actor=principal.email, action="user_created", entity_type="user", entity_id=str(user.id), details={"role": user.role}))
    session.commit()
    logger.info("User account created: %s (%s)", user.email, user.role)
    return UserRead.model_validate(user)


@router.patch("/users/{user_id}", response_model=UserRead)
def update_user(user_id: str, request: UserUpdate, principal: Principal = Depends(get_current_principal), session: Session = Depends(get_db_session)) -> UserRead:
    require_admin(principal)
    if not get_settings().auth_required:
        raise HTTPException(status_code=409, detail="Enable authentication before managing users")
    try:
        target_id = UUID(user_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Invalid user identifier") from exc
    target = session.get(User, target_id)
    if target is None:
        raise HTTPException(status_code=404, detail="User not found")
    if principal.user_id == target.id and (request.role == "user" or request.is_active is False):
        raise HTTPException(status_code=409, detail="You cannot remove your own administrator access")
    demotes_admin = target.role == "admin" and (request.role == "user" or request.is_active is False)
    if demotes_admin:
        active_admins = session.scalar(select(func.count(User.id)).where(User.role == "admin", User.is_active.is_(True))) or 0
        if active_admins <= 1:
            raise HTTPException(status_code=409, detail="The last active administrator cannot be removed")
    before = {"role": target.role, "is_active": target.is_active}
    if request.role is not None:
        target.role = request.role
    if request.is_active is not None:
        target.is_active = request.is_active
    session.add(AuditLog(actor=principal.email, action="user_updated", entity_type="user", entity_id=str(target.id),
                         details={"before": before, "after": {"role": target.role, "is_active": target.is_active}}))
    session.commit()
    session.refresh(target)
    return UserRead.model_validate(target)
