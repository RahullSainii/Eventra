from secrets import token_urlsafe

from argon2.exceptions import VerifyMismatchError
from sqlalchemy import select

from backend.database import get_engine, users
from backend.registration import password_hasher
from backend.tokens import issue_access_token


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

    return issue_access_token(account.id)
