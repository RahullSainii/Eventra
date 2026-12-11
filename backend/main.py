from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel, SecretStr

from backend.bookings import router as bookings_router
from backend.events import router as events_router
from backend.login import authenticate
from backend.registration import create_account


app = FastAPI()
app.include_router(events_router)
app.include_router(bookings_router)


class Credentials(BaseModel):
    email: str
    password: SecretStr

    @property
    def normalized_email(self) -> str:
        return self.email.strip().lower()


@app.post("/api/auth/register", status_code=status.HTTP_201_CREATED)
def register(request: Credentials) -> dict[str, str]:
    email = request.normalized_email
    account_id = create_account(email, request.password.get_secret_value())
    if account_id is None:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Email is already registered.")
    return {"id": str(account_id), "email": email}


@app.post("/api/auth/login")
def login(request: Credentials) -> dict[str, str]:
    token = authenticate(request.normalized_email, request.password.get_secret_value())
    if token is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")
    return {"access_token": token, "token_type": "bearer"}
