"""Shared base – Create an Administrator account – owner: Muhammad Hammad – implements FR-UI-01 (roles)

Registration through the web interface creates only Clients (UC-01). This command creates one
Administrator. Run it through scripts\\create_admin.ps1, which asks for the password safely.

    python -m app.create_admin --name "Admin" --email admin@example.com
The password is read from the environment variable FYP_ADMIN_PASSWORD (set by the script),
or asked on the console if that variable is empty.
"""
from __future__ import annotations

import argparse
import getpass
import os
import sys

from pydantic import TypeAdapter, ValidationError
from pydantic import EmailStr

from app.core.db import SessionLocal, init_db
from app.models import Role
from app.services import users


def create_admin(name: str, email: str, password: str) -> str:
    """Create the Administrator and return a short message. Raises ValueError on bad input."""
    if not name.strip():
        raise ValueError("Name must not be empty.")
    try:
        email = TypeAdapter(EmailStr).validate_python(email)
    except ValidationError:
        raise ValueError("Please give a valid e-mail address.")
    if len(password) < 8 or len(password.encode("utf-8")) > 72:
        raise ValueError("The password must have 8 to 72 characters.")
    init_db()
    with SessionLocal() as db:
        try:
            user = users.register(db, name, email, password, role=Role.ADMIN)
        except users.EmailAlreadyRegistered:
            raise ValueError(f"A user with the e-mail {email} already exists.")
        return f"Administrator created: {user.name} <{user.email}>"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create an Administrator account.")
    parser.add_argument("--name", required=True)
    parser.add_argument("--email", required=True)
    args = parser.parse_args(argv)
    password = os.environ.get("FYP_ADMIN_PASSWORD") or getpass.getpass("Password (8+ characters): ")
    try:
        print(create_admin(args.name, args.email, password))
        return 0
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
