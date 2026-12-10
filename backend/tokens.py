import os
from datetime import datetime, timedelta, timezone
from uuid import UUID

import jwt


ISSUER = "event-ticket-booking"
AUDIENCE = "event-ticket-api"
ALGORITHM = "HS256"


def _signing_key() -> str:
    key = os.environ["JWT_SECRET"]
    if len(key.encode("utf-8")) < 32:
        raise RuntimeError("JWT_SECRET must contain at least 32 bytes")
    return key


def issue_access_token(account_id: UUID) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {"sub": str(account_id), "iss": ISSUER, "aud": AUDIENCE,
         "iat": now, "exp": now + timedelta(minutes=15)},
        _signing_key(),
        algorithm=ALGORITHM,
    )


def verified_account_id(token: str) -> UUID:
    claims = jwt.decode(
        token, _signing_key(), algorithms=[ALGORITHM], issuer=ISSUER, audience=AUDIENCE,
        options={"require": ["sub", "iss", "aud", "iat", "exp"]},
    )
    return UUID(claims["sub"])
