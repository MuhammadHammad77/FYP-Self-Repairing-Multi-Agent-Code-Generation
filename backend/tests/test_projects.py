"""Module M4 – project API tests – owner: Muhammad Hammad – UC-02 steps 1–2, NFR 4.2.4"""
import uuid

from app.core.db import SessionLocal
from app.models import Role, User
from tests.conftest import register_and_login

REQUEST = "A small clinic wants patients to book appointments with a doctor; the receptionist can cancel or reschedule."


def test_create_project_is_stored_as_submitted(client):
    headers = register_and_login(client)
    r = client.post("/api/projects", json={"app_type": "BOOKING", "client_request": REQUEST}, headers=headers)
    assert r.status_code == 201, r.text
    p = r.json()
    assert p["status"] == "Submitted" and p["config"] == "FULL" and p["app_type"] == "BOOKING"
    assert p["repair_cycles_used"] == 0 and p["tokens_used"] == 0 and p["guidance_used"] is False
    assert p["title"].startswith("A small clinic wants")


def test_request_must_not_be_empty_or_too_long(client):
    headers = register_and_login(client)
    r = client.post("/api/projects", json={"client_request": "   "}, headers=headers)
    assert r.status_code == 422 and "describe" in r.json()["detail"]
    r = client.post("/api/projects", json={"client_request": "x" * 5001}, headers=headers)
    assert r.status_code == 422 and "5000" in r.json()["detail"]
    assert client.post("/api/projects", json={"client_request": "x" * 5000}, headers=headers).status_code == 201


def test_only_booking_is_allowed_now(client):
    headers = register_and_login(client)
    r = client.post("/api/projects", json={"app_type": "INVENTORY", "client_request": REQUEST}, headers=headers)
    assert r.status_code == 422 and "Booking" in r.json()["detail"]


def test_projects_need_login(client):
    assert client.post("/api/projects", json={"client_request": REQUEST}).status_code == 401
    assert client.get("/api/projects").status_code == 401


def test_client_sees_only_own_projects(client):
    a = register_and_login(client, "a@example.com")
    b = register_and_login(client, "b@example.com")
    pa = client.post("/api/projects", json={"client_request": REQUEST}, headers=a).json()
    client.post("/api/projects", json={"client_request": "Hotel room booking"}, headers=b)
    assert [p["project_id"] for p in client.get("/api/projects", headers=a).json()] == [pa["project_id"]]
    assert client.get(f"/api/projects/{pa['project_id']}", headers=a).status_code == 200
    assert client.get(f"/api/projects/{pa['project_id']}", headers=b).status_code == 404
    assert client.get(f"/api/projects/{uuid.uuid4()}", headers=a).status_code == 404


def test_admin_sees_all_projects(client):
    a = register_and_login(client, "a@example.com")
    client.post("/api/projects", json={"client_request": REQUEST}, headers=a)
    admin = register_and_login(client, "admin@example.com")
    with SessionLocal() as db:
        db.query(User).filter(User.email == "admin@example.com").update({User.role: Role.ADMIN.value})
        db.commit()
    assert len(client.get("/api/projects", headers=admin).json()) == 1
