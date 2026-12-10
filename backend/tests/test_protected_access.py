from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient


def test_protected_route_requires_a_bearer_token():
    from backend.auth import get_current_user

    app = FastAPI()

    @app.get("/protected", dependencies=[Depends(get_current_user)])
    def protected():
        return {"message": "Access granted"}

    with TestClient(app) as client:
        response = client.get("/protected")

    assert response.status_code == 401, response.text
