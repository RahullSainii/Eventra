from uuid import uuid4

import psycopg
import pytest
from argon2 import PasswordHasher, extract_parameters
from argon2.low_level import Type
from fastapi.testclient import TestClient

from backend.main import app


@pytest.fixture(autouse=True)
def database_url(monkeypatch):
    url = "postgresql://kata_test:local_test_only@127.0.0.1:55432/kata_test"
    monkeypatch.setenv("DATABASE_URL", url)
    return url


def test_register_with_email_and_password_returns_created_account():
    email = f"reader-{uuid4().hex}@example.com"
    with TestClient(app) as client:
        response = client.post(
            "/api/auth/register",
            json={"email": email, "password": "Example-only-passphrase1!"},
        )

    assert response.status_code == 201, response.text
    account = response.json()
    assert account["id"]
    assert account["email"] == email
    assert "password" not in account
    assert "password_hash" not in account


def test_registration_persists_account_with_hashed_password(database_url):
    email = f"reader-{uuid4().hex}@example.com"
    password = "Example-only-passphrase1!"

    with TestClient(app) as client:
        response = client.post(
            "/api/auth/register", json={"email": email, "password": password}
        )
    assert response.status_code == 201, response.text

    with psycopg.connect(database_url, connect_timeout=5) as connection:
        row = connection.execute(
            "SELECT id, password_hash FROM users WHERE email = %s", (email,)
        ).fetchone()

    assert row is not None, "Registration returned 201 without storing the account"
    account_id, password_hash = row
    assert str(account_id) == response.json()["id"]
    assert password_hash != password
    assert extract_parameters(password_hash).type == Type.ID
    assert PasswordHasher().verify(password_hash, password)
