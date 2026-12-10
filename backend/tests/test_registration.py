from fastapi.testclient import TestClient

from backend.main import app


def test_register_with_email_and_password_returns_created_account():
    with TestClient(app) as client:
        response = client.post(
            "/api/auth/register",
            json={"email": "reader@example.com", "password": "Example-only-passphrase1!"},
        )

    assert response.status_code == 201, response.text
    account = response.json()
    assert account["id"]
    assert account["email"] == "reader@example.com"
    assert "password" not in account
    assert "password_hash" not in account
