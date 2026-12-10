from uuid import uuid4

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from backend.auth import get_current_user
from backend.main import app


protected_app = FastAPI()


@protected_app.get("/protected")
def protected(user=Depends(get_current_user)):
    return {"id": str(user.id), "email": user.email}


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
