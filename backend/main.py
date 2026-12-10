from uuid import uuid4

from fastapi import FastAPI, status
from pydantic import BaseModel, SecretStr


app = FastAPI()


class RegistrationRequest(BaseModel):
    email: str
    password: SecretStr


@app.post("/api/auth/register", status_code=status.HTTP_201_CREATED)
def register(request: RegistrationRequest) -> dict[str, str]:
    return {"id": str(uuid4()), "email": request.email}
