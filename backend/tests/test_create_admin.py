"""Shared base – create_admin tests – owner: Muhammad Hammad – FR-UI-01 roles"""
import os
import subprocess
from pathlib import Path

import pytest

from app.core.db import SessionLocal
from app.create_admin import create_admin
from app.models import User
from tests.conftest import TEST_DB_PATH

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "create_admin.ps1"


def test_create_admin_creates_administrator(client):
    assert "Administrator created" in create_admin("Admin", "Admin@Example.com", "adminpass1")
    with SessionLocal() as db:
        assert db.query(User).one().role == "ADMIN"
    r = client.post("/api/auth/login", json={"email": "admin@example.com", "password": "adminpass1"})
    assert r.status_code == 200 and r.json()["user"]["role"] == "ADMIN"


def test_create_admin_rejects_bad_input():
    with pytest.raises(ValueError, match="8 to 72"):
        create_admin("Admin", "admin@example.com", "short")
    with pytest.raises(ValueError, match="valid e-mail"):
        create_admin("Admin", "not-an-email", "adminpass1")
    create_admin("Admin", "admin@example.com", "adminpass1")
    with pytest.raises(ValueError, match="already exists"):
        create_admin("Admin", "admin@example.com", "adminpass1")


def test_powershell_script_end_to_end():
    env = {**os.environ, "FYP_ADMIN_PASSWORD": "adminpass1", "DATABASE_URL": f"sqlite:///{TEST_DB_PATH.as_posix()}"}
    cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPT),
           "-Name", "Script Admin", "-Email", "script-admin@example.com"]
    r = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "Administrator created: Script Admin <script-admin@example.com>" in r.stdout
    assert "adminpass1" not in r.stdout + r.stderr
    with SessionLocal() as db:
        assert db.query(User).filter_by(email="script-admin@example.com").one().role == "ADMIN"
    r2 = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=120)
    assert r2.returncode == 1 and "already exists" in r2.stderr
