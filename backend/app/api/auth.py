"""Module M4 – Web interface API: authentication – owner: Muhammad Hammad – implements FR-UI-01 (UC-01)"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_db
from app.core.security import create_access_token, get_current_user
from app.models import User
from app.schemas.auth import LoginRequest, RegisterRequest, TokenOut, UserOut
from app.services import users

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(body: RegisterRequest, db: Session = Depends(get_db)) -> User:
    """Create a Client account (UC-01 step 2). Administrators are created with scripts\\create_admin.ps1."""
    try:
        return users.register(db, body.name, body.email, body.password)
    except users.EmailAlreadyRegistered:
        raise HTTPException(status.HTTP_409_CONFLICT, "This e-mail is already registered.")


@router.post("/login", response_model=TokenOut)
def login(body: LoginRequest, db: Session = Depends(get_db)) -> TokenOut:
    user = users.authenticate(db, body.email, body.password)
    if user is None:  # same message for wrong e-mail and wrong password (UC-01 3a)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid e-mail or password.")
    return TokenOut(
        access_token=create_access_token(user),
        expires_in_s=settings.jwt_expire_hours * 3600,
        user=UserOut.model_validate(user),
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(_: User = Depends(get_current_user)) -> Response:
    """Sessions are stateless JWTs: the client discards its token (UC-01 4a)."""
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> User:
    return user
