"""Shared base – Authentication and access control – owner: Muhammad Hammad – implements FR-UI-01, NFR 4.2.3–4.2.4

bcrypt password hashes, JWT sessions valid for 24 hours, and the FastAPI dependencies that
check the logged-in user and the Administrator role.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import get_jwt_secret, settings
from app.core.db import get_db
from app.models import Role, User

_bearer = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    """Salted bcrypt hash (the salt is stored inside the hash)."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("ascii")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("ascii"))
    except ValueError:
        return False


def create_access_token(user: User, expires_in: timedelta | None = None) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user.user_id),
        "role": user.role,
        "iat": now,
        "exp": now + (expires_in or timedelta(hours=settings.jwt_expire_hours)),
    }
    return jwt.encode(payload, get_jwt_secret(), algorithm=settings.jwt_algorithm)


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED, detail=detail, headers={"WWW-Authenticate": "Bearer"}
    )


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer), db: Session = Depends(get_db)
) -> User:
    if creds is None:
        raise _unauthorized("Please log in first.")
    try:
        payload = jwt.decode(creds.credentials, get_jwt_secret(), algorithms=[settings.jwt_algorithm])
        user_id = uuid.UUID(payload["sub"])
    except jwt.ExpiredSignatureError:
        raise _unauthorized("Your session has expired. Please log in again.")
    except (jwt.PyJWTError, KeyError, ValueError):
        raise _unauthorized("Invalid session. Please log in again.")
    user = db.get(User, user_id)
    if user is None:
        raise _unauthorized("Invalid session. Please log in again.")
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != Role.ADMIN.value:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Administrators only.")
    return user
