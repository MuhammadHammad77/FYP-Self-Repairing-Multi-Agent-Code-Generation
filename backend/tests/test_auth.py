"""Shared base – auth tests – owner: Muhammad Hammad – FR-UI-01, UC-01"""
import logging
from datetime import timedelta

import jwt
from fastapi import Depends
from fastapi.testclient import TestClient

from app.core import config
from app.core.db import SessionLocal
from app.core.security import create_access_token, require_admin
from app.main import app
from app.models import Role, User
from tests.conftest import register_and_login


def test_register_creates_client_with_bcrypt_hash(client):
    r = client.post("/api/auth/register", json={"name": "Ali", "email": "Ali@Example.com", "password": "secret123"})
    assert r.status_code == 201
    body = r.json()
    assert body["role"] == "CLIENT" and body["email"] == "ali@example.com"
    assert "password" not in str(body)
    with SessionLocal() as db:
        user = db.query(User).one()
        assert user.password_hash.startswith("$2") and "secret123" not in user.password_hash


def test_register_cannot_create_admin(client):
    r = client.post("/api/auth/register", json={"name": "X", "email": "x@example.com", "password": "secret123", "role": "ADMIN"})
    assert r.status_code == 201 and r.json()["role"] == "CLIENT"


def test_duplicate_email_is_rejected(client):
    data = {"name": "A", "email": "a@example.com", "password": "secret123"}
    assert client.post("/api/auth/register", json=data).status_code == 201
    r = client.post("/api/auth/register", json={**data, "email": "A@EXAMPLE.com"})
    assert r.status_code == 409
    assert "already registered" in r.json()["detail"]


def test_invalid_register_input(client):
    assert client.post("/api/auth/register", json={"name": "A", "email": "not-an-email", "password": "secret123"}).status_code == 422
    r = client.post("/api/auth/register", json={"name": "A", "email": "a@example.com", "password": "short"})
    assert r.status_code == 422 and "password" in r.json()["detail"]
    assert client.post("/api/auth/register", json={"name": "   ", "email": "a@example.com", "password": "secret123"}).status_code == 422


def test_login_returns_24_hour_jwt(client):
    client.post("/api/auth/register", json={"name": "A", "email": "a@example.com", "password": "secret123"})
    r = client.post("/api/auth/login", json={"email": "a@example.com", "password": "secret123"})
    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "bearer" and body["expires_in_s"] == 24 * 3600
    claims = jwt.decode(body["access_token"], config.get_jwt_secret(), algorithms=["HS256"])
    assert claims["exp"] - claims["iat"] == 24 * 3600
    assert claims["role"] == "CLIENT"


def test_wrong_password_and_unknown_email_give_same_message(client):
    client.post("/api/auth/register", json={"name": "A", "email": "a@example.com", "password": "secret123"})
    r1 = client.post("/api/auth/login", json={"email": "a@example.com", "password": "wrongpass"})
    r2 = client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "secret123"})
    assert r1.status_code == r2.status_code == 401
    assert r1.json()["detail"] == r2.json()["detail"] == "Invalid e-mail or password."


def test_me_and_logout_need_a_valid_token(client):
    headers = register_and_login(client)
    assert client.get("/api/auth/me", headers=headers).json()["email"] == "client@example.com"
    assert client.post("/api/auth/logout", headers=headers).status_code == 204
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer abc.def.ghi"}).status_code == 401


def test_expired_and_tampered_tokens_are_rejected(client):
    register_and_login(client)
    with SessionLocal() as db:
        user = db.query(User).one()
    expired = create_access_token(user, expires_in=timedelta(seconds=-1))
    r = client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert r.status_code == 401 and "expired" in r.json()["detail"]
    forged = jwt.encode({"sub": str(user.user_id), "role": "ADMIN"}, "another-secret-that-is-long-enough-for-hs256", algorithm="HS256")
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401


def test_require_admin_blocks_clients(client):
    @app.get("/api/_test/admin-only")
    def _admin_only(user: User = Depends(require_admin)):
        return {"ok": True}

    try:
        headers = register_and_login(client)
        assert client.get("/api/_test/admin-only", headers=headers).status_code == 403
        with SessionLocal() as db:
            db.query(User).update({User.role: Role.ADMIN.value})
            db.commit()
        assert client.get("/api/_test/admin-only", headers=headers).status_code == 200
    finally:
        app.router.routes = [r for r in app.router.routes if getattr(r, "path", "") != "/api/_test/admin-only"]


def test_missing_jwt_secret_is_generated_with_warning(monkeypatch, caplog):
    monkeypatch.setattr(config.settings, "jwt_secret", None)
    with caplog.at_level(logging.WARNING, logger="app.config"):
        first = config.get_jwt_secret()
    assert len(first) >= 32
    assert "JWT_SECRET is not set" in caplog.text
    assert config.get_jwt_secret() == first  # generated only once per run


def test_database_error_gives_clear_message(monkeypatch):
    from sqlalchemy.exc import OperationalError

    from app.services import users

    def broken(*args, **kwargs):
        raise OperationalError("SELECT 1", {}, Exception("disk I/O error"))

    monkeypatch.setattr(users, "authenticate", broken)
    with TestClient(app, raise_server_exceptions=False) as c:
        r = c.post("/api/auth/login", json={"email": "a@example.com", "password": "secret123"})
    assert r.status_code == 503
    assert "try again later" in r.json()["detail"]
