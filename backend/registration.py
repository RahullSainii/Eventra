from uuid import UUID, uuid4

from argon2 import PasswordHasher
from sqlalchemy.dialects.postgresql import insert

from backend.database import get_engine, users


password_hasher = PasswordHasher()


def create_account(email: str, password: str) -> UUID | None:
    password_hash = password_hasher.hash(password)
    statement = (
        insert(users)
        .values(id=uuid4(), email=email, password_hash=password_hash)
        .on_conflict_do_nothing(index_elements=[users.c.email])
        .returning(users.c.id)
    )
    with get_engine().begin() as connection:
        return connection.execute(statement).scalar_one_or_none()
