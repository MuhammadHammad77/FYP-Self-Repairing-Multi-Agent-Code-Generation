"""Shared base – User accounts – owner: Muhammad Hammad – implements FR-UI-01 (UC-01)"""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import hash_password, verify_password
from app.models import Role, User


class EmailAlreadyRegistered(Exception):
    pass


def normalize_email(email: str) -> str:
    return email.strip().lower()


def find_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(func.lower(User.email) == normalize_email(email)))


def register(db: Session, name: str, email: str, password: str, role: Role = Role.CLIENT) -> User:
    """Create a user. Registration through the API always uses Role.CLIENT (UC-01 step 2)."""
    if find_by_email(db, email) is not None:
        raise EmailAlreadyRegistered(email)
    user = User(name=name.strip(), email=normalize_email(email), password_hash=hash_password(password), role=role.value)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def authenticate(db: Session, email: str, password: str) -> User | None:
    user = find_by_email(db, email)
    if user is None or not verify_password(password, user.password_hash):
        return None
    return user
