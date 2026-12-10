import os
from time import time
from uuid import uuid4

import jwt
from fastapi.testclient import TestClient

from backend.main import app


def test_registered_user_can_log_in_and_receive_an_access_token():
    credentials = {
        "email": f"reader-{uuid4().hex}@example.com",
        "password": "Example-only-passphrase1!",
    }
    with TestClient(app) as client:
        registered = client.post("/api/auth/register", json=credentials)
        assert registered.status_code == 201, registered.text

        response = client.post("/api/auth/login", json=credentials)

    assert response.status_code == 200, response.text
    token = response.json()["access_token"]
    assert isinstance(token, str)
    assert token.strip()


def test_login_issues_signed_token_for_registered_user_valid_for_fifteen_minutes():
    credentials = {
        "email": f"reader-{uuid4().hex}@example.com",
        "password": "Example-only-passphrase1!",
    }
    with TestClient(app) as client:
        registered = client.post("/api/auth/register", json=credentials)
        assert registered.status_code == 201, registered.text
        before_login = int(time())
        response = client.post("/api/auth/login", json=credentials)
        after_login = int(time())

    assert response.status_code == 200, response.text
    claims = jwt.decode(
        response.json()["access_token"],
        os.environ["JWT_SECRET"],
        algorithms=["HS256"],
        issuer="event-ticket-booking",
        audience="event-ticket-api",
        options={"require": ["sub", "iss", "aud", "iat", "exp"]},
    )
    assert claims["sub"] == registered.json()["id"]
    assert before_login <= claims["iat"] <= after_login
    assert claims["exp"] - claims["iat"] == 15 * 60


def test_wrong_password_and_unknown_email_receive_the_same_unauthorized_response():
    email = f"reader-{uuid4().hex}@example.com"
    with TestClient(app) as client:
        registered = client.post(
            "/api/auth/register", json={"email": email, "password": "Original-passphrase1!"}
        )
        assert registered.status_code == 201, registered.text

        wrong_password = client.post(
            "/api/auth/login", json={"email": email, "password": "Wrong-passphrase2!"}
        )
        unknown_email = client.post(
            "/api/auth/login",
            json={"email": f"unknown-{uuid4().hex}@example.com", "password": "Wrong-passphrase2!"},
        )

    for response in (wrong_password, unknown_email):
        assert response.status_code == 401, response.text
        assert response.json() == {"detail": "Invalid email or password."}
