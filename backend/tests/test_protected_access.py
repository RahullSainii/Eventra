import os
from uuid import UUID, uuid4

import jwt
import psycopg
import pytest

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from backend.auth import get_current_user, require_admin
from backend.main import app


protected_app = FastAPI()


@protected_app.get("/protected")
def protected(user=Depends(get_current_user)):
    return {"id": str(user.id), "email": user.email}


@protected_app.get("/admin", dependencies=[Depends(require_admin)])
def admin_only():
    return {"message": "Admin access granted"}


def test_protected_route_requires_a_bearer_token():
    with TestClient(protected_app) as client:
        response = client.get("/protected")

    assert response.status_code == 401, response.text


def test_valid_login_token_grants_access_and_resolves_registered_user():
    credentials = {
        "email": f"reader-{uuid4().hex}@example.com",
        "password": "Example-only-passphrase1!",
    }
    with TestClient(app) as client:
        registered = client.post("/api/auth/register", json=credentials)
        assert registered.status_code == 201, registered.text
        login = client.post("/api/auth/login", json=credentials)
        assert login.status_code == 200
        token = login.json()["access_token"]

    with TestClient(protected_app) as client:
        response = client.get("/protected", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 200, response.text
    assert response.json() == {"id": registered.json()["id"], "email": credentials["email"]}


@pytest.fixture
def login_token(database_url):
    credentials = {"email": "token-regression@example.com", "password": "Example-passphrase1!"}
    with TestClient(app) as client:
        registered = client.post("/api/auth/register", json=credentials)
        assert registered.status_code == 201, registered.text
        account_id = UUID(registered.json()["id"])
        try:
            login = client.post("/api/auth/login", json=credentials)
            assert login.status_code == 200
            yield account_id, login.json()["access_token"]
        finally:
            with psycopg.connect(database_url) as connection:
                connection.execute("DELETE FROM users WHERE id = %s", (account_id,))


def test_current_account_exposes_only_public_fields_and_tracks_role(login_token, database_url):
    account_id, token = login_token
    expected = {"id": str(account_id), "email": "token-regression@example.com"}
    with TestClient(app, headers={"Authorization": f"Bearer {token}"}) as client:
        customer = client.get("/api/auth/me")
        assert customer.status_code == 200
        assert customer.json() == {**expected, "role": "user"}
        with psycopg.connect(database_url) as connection:
            connection.execute("UPDATE users SET role = 'admin' WHERE id = %s", (account_id,))
        admin = client.get("/api/auth/me")
        assert admin.status_code == 200
        assert admin.json() == {**expected, "role": "admin"}


@pytest.mark.parametrize("case", ["missing", "invalid", "expired", "deleted"])
def test_current_account_rejects_unauthorized_requests(login_token, database_url, case):
    account_id, token = login_token
    if case == "expired":
        key = os.environ["JWT_SECRET"]
        claims = jwt.decode(token, key, algorithms=["HS256"], audience="event-ticket-api")
        token = jwt.encode({**claims, "iat": 1, "exp": 901}, key, algorithm="HS256")
    elif case == "deleted":
        with psycopg.connect(database_url) as connection:
            connection.execute("DELETE FROM users WHERE id = %s", (account_id,))
    elif case == "invalid":
        token = "invalid"
    headers = {} if case == "missing" else {"Authorization": f"Bearer {token}"}
    with TestClient(app) as client:
        response = client.get("/api/auth/me", headers=headers)
    assert response.status_code == 401
    assert set(response.json()) == {"detail"}


def assert_token_is_rejected(token):
    with TestClient(protected_app, raise_server_exceptions=False) as client:
        response = client.get("/protected", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401, response.text
    assert response.json() == {"detail": "Invalid access token."}
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_rejects_malformed_token():
    assert_token_is_rejected("not-a-jwt")


@pytest.mark.parametrize(
    ("claim_changes", "omit_subject", "wrong_key"),
    [
        pytest.param({"iat": 1, "exp": 901}, False, False, id="expired"),
        pytest.param({}, False, True, id="wrong-signature"),
        pytest.param({"iss": "different-issuer"}, False, False, id="wrong-issuer"),
        pytest.param({"aud": "different-api"}, False, False, id="wrong-audience"),
        pytest.param({}, True, False, id="missing-subject"),
        pytest.param({"sub": "invalid-uuid"}, False, False, id="invalid-subject"),
    ],
)
def test_rejects_invalid_signed_token(login_token, claim_changes, omit_subject, wrong_key):
    _, token = login_token
    key = os.environ["JWT_SECRET"]
    claims = jwt.decode(token, key, algorithms=["HS256"], audience="event-ticket-api")
    claims.update(claim_changes)
    if omit_subject:
        del claims["sub"]
    signing_key = "incorrect-test-signing-key-of-at-least-32-bytes" if wrong_key else key
    assert_token_is_rejected(jwt.encode(claims, signing_key, algorithm="HS256"))


def test_rejects_previously_valid_token_after_account_deletion(login_token, database_url):
    account_id, token = login_token
    with TestClient(protected_app) as client:
        response = client.get("/protected", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json()["id"] == str(account_id)

    with psycopg.connect(database_url) as connection:
        deleted = connection.execute("DELETE FROM users WHERE id = %s", (account_id,))
        assert deleted.rowcount == 1
    assert_token_is_rejected(token)


def test_authenticated_customer_is_forbidden_from_admin_route(login_token):
    account_id, token = login_token
    headers = {"Authorization": f"Bearer {token}"}
    with TestClient(protected_app) as client:
        authenticated = client.get("/protected", headers=headers)
    assert authenticated.status_code == 200
    assert authenticated.json()["id"] == str(account_id)

    with TestClient(protected_app) as client:
        response = client.get("/admin", headers=headers)
    assert response.status_code == 403, response.text


def test_existing_token_grants_admin_access_after_promotion(login_token, database_url):
    account_id, token = login_token
    headers = {"Authorization": f"Bearer {token}"}
    with TestClient(protected_app) as client:
        before = client.get("/admin", headers=headers)
        assert before.status_code == 403, before.text

        with psycopg.connect(database_url) as connection:
            promoted = connection.execute(
                "UPDATE users SET role = 'admin' WHERE id = %s AND role = 'user'",
                (account_id,),
            )
            assert promoted.rowcount == 1

        after = client.get("/admin", headers=headers)
        assert after.status_code == 200, after.text
