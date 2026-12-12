from uuid import uuid4

import psycopg
import pytest
from argon2 import PasswordHasher, extract_parameters
from argon2.low_level import Type
from fastapi.testclient import TestClient

from backend.main import app


@pytest.mark.parametrize(
    ("email", "password"),
    [
        pytest.param("", "Example-only-passphrase1!", id="empty-email"),
        pytest.param(" \t\n", "Example-only-passphrase1!", id="blank-email"),
        pytest.param(f"reader-{uuid4().hex}@example.com", "", id="empty-password"),
    ],
)
def test_registration_rejects_empty_credentials_without_creating_account(database_url, email, password):
    def matching_accounts():
        with psycopg.connect(database_url, connect_timeout=5) as connection:
            return connection.execute(
                "SELECT id FROM users WHERE email IN (%s, %s)", (email, email.strip().lower())
            ).fetchall()

    before = matching_accounts()
    with TestClient(app) as client:
        response = client.post("/api/auth/register", json={"email": email, "password": password})
    assert (response.status_code, matching_accounts()) == (422, before)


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


def test_duplicate_registration_with_different_casing_preserves_account(database_url):
    email = f"reader-{uuid4().hex}@example.com"
    lookup = "SELECT id, email, password_hash, role FROM users WHERE lower(email) = %s"

    with TestClient(app, raise_server_exceptions=False) as client:
        created = client.post(
            "/api/auth/register", json={"email": email, "password": "Original-passphrase1!"}
        )
        assert created.status_code == 201, created.text
        with psycopg.connect(database_url, connect_timeout=5) as connection:
            original = connection.execute(lookup, (email,)).fetchall()
        assert len(original) == 1
        assert str(original[0][0]) == created.json()["id"]

        duplicate = client.post(
            "/api/auth/register",
            json={"email": email.upper(), "password": "Different-passphrase2!"},
        )

    with psycopg.connect(database_url, connect_timeout=5) as connection:
        after = connection.execute(lookup, (email,)).fetchall()
    assert after == original
    assert duplicate.status_code == 409, duplicate.text


def test_public_registration_with_admin_role_creates_regular_user(database_url):
    email = f"reader-{uuid4().hex}@example.com"
    with TestClient(app) as client:
        response = client.post(
            "/api/auth/register",
            json={"email": email, "password": "Example-only-passphrase1!", "role": "admin"},
        )
    assert response.status_code == 201, response.text

    with psycopg.connect(database_url, connect_timeout=5) as connection:
        row = connection.execute(
            "SELECT id, role FROM users WHERE email = %s", (email,)
        ).fetchone()
    assert row is not None
    account_id, stored_role = row
    assert str(account_id) == response.json()["id"]
    assert stored_role == "user"
