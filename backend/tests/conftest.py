"""Shared base – test setup – owner: Muhammad Hammad

Every test run uses its own temporary SQLite file and fake LLM mode, so the real platform
database is never touched and no internet or API key is needed.
"""
import atexit
import os
import shutil
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="fyp_tests_"))
atexit.register(shutil.rmtree, _TMP, ignore_errors=True)  # remove the temporary test files at the end
os.environ["DATABASE_URL"] = f"sqlite:///{(_TMP / 'test_platform.db').as_posix()}"
os.environ["CHECKPOINT_PATH"] = str(_TMP / "test_checkpoints.db")
os.environ["PIPELINE_INLINE"] = "true"  # tests need no waiting: the pipeline runs inside the request
os.environ["LLM_MODE"] = "fake"
os.environ["JWT_SECRET"] = "test-secret-only-for-automated-tests-0123456789"
os.environ["GOOGLE_API_KEY"] = ""  # empty, so the key in .env is not used
os.environ["WORKSPACES_DIR"] = str(_TMP / "workspaces")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.db import Base, engine, init_db  # noqa: E402
from app.main import app  # noqa: E402

TEST_DB_PATH = _TMP / "test_platform.db"
atexit.register(engine.dispose)  # runs before the folder is removed (atexit is last-in, first-out)


@pytest.fixture(autouse=True)
def fresh_database():
    """Empty database (all tables + default settings row) for every test."""
    Base.metadata.drop_all(engine)
    init_db()
    yield


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def register_and_login(client, email="client@example.com", password="secret123", name="Client One"):
    r = client.post("/api/auth/register", json={"name": name, "email": email, "password": password})
    assert r.status_code == 201, r.text
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}
