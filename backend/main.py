from fastapi import FastAPI, status
from pydantic import BaseModel, SecretStr

from backend.registration import create_account


app = FastAPI()


class RegistrationRequest(BaseModel):
    email: str
    password: SecretStr


@app.post("/api/auth/register", status_code=status.HTTP_201_CREATED)
def register(request: RegistrationRequest) -> dict[str, str]:
    email = request.email.strip().lower()
    account_id = create_account(email, request.password.get_secret_value())
    return {"id": str(account_id), "email": email}
