import os
from datetime import datetime, timedelta, timezone
from secrets import token_urlsafe

import jwt
from argon2.exceptions import VerifyMismatchError
from sqlalchemy import select

from backend.database import get_engine, users
from backend.registration import password_hasher


# Keep password verification work comparable for unknown and registered emails.
_dummy_password_hash = password_hasher.hash(token_urlsafe(32))


def authenticate(email: str, password: str) -> str | None:
    statement = select(users.c.id, users.c.password_hash).where(users.c.email == email)
    with get_engine().connect() as connection:
        account = connection.execute(statement).one_or_none()

    stored_hash = account.password_hash if account is not None else _dummy_password_hash
    try:
        password_hasher.verify(stored_hash, password)
    except VerifyMismatchError:
        return None
    if account is None:
        return None

    signing_key = os.environ["JWT_SECRET"]
    if len(signing_key.encode("utf-8")) < 32:
        raise RuntimeError("JWT_SECRET must contain at least 32 bytes")
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {
            "sub": str(account.id),
            "iss": "event-ticket-booking",
            "aud": "event-ticket-api",
            "iat": now,
            "exp": now + timedelta(minutes=15),
        },
        signing_key,
        algorithm="HS256",
    )
