from typing import Literal
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, status
from pydantic import BaseModel, SecretStr

from backend.auth import get_current_user
from backend.bookings import router as bookings_router
from backend.events import router as events_router
from backend.login import authenticate
from backend.registration import create_account


app = FastAPI()
app.include_router(events_router)
app.include_router(bookings_router)


class CurrentAccount(BaseModel):
    id: UUID
    email: str
    role: Literal["user", "admin"]


@app.get("/api/auth/me")
def current_account(account=Depends(get_current_user)) -> CurrentAccount:
    return CurrentAccount(id=account.id, email=account.email, role=account.role)


class Credentials(BaseModel):
    email: str
    password: SecretStr

    @property
    def normalized_email(self) -> str:
        return self.email.strip().lower()


@app.post("/api/auth/register", status_code=status.HTTP_201_CREATED)
def register(request: Credentials) -> dict[str, str]:
    email = request.normalized_email
    password = request.password.get_secret_value()
    if not email:
        raise HTTPException(422, detail="Email is required.")
    if not password:
        raise HTTPException(422, detail="Password is required.")
    account_id = create_account(email, password)
    if account_id is None:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Email is already registered.")
    return {"id": str(account_id), "email": email}


@app.post("/api/auth/login")
def login(request: Credentials) -> dict[str, str]:
    token = authenticate(request.normalized_email, request.password.get_secret_value())
    if token is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")
    return {"access_token": token, "token_type": "bearer"}
