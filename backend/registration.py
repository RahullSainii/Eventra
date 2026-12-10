from uuid import UUID, uuid4

from argon2 import PasswordHasher
from sqlalchemy import insert

from backend.database import get_engine, users


password_hasher = PasswordHasher()


def create_account(email: str, password: str) -> UUID:
    account_id = uuid4()
    password_hash = password_hasher.hash(password)
    with get_engine().begin() as connection:
        connection.execute(
            insert(users).values(id=account_id, email=email, password_hash=password_hash)
        )
    return account_id
