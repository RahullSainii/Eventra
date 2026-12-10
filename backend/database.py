import os
from functools import lru_cache

import sqlalchemy as sa


metadata = sa.MetaData()
users = sa.Table(
    "users",
    metadata,
    sa.Column("id", sa.Uuid, primary_key=True),
    sa.Column("email", sa.Text, nullable=False, unique=True),
    sa.Column("password_hash", sa.Text, nullable=False),
    sa.Column("role", sa.Text, nullable=False, server_default="user"),
    sa.CheckConstraint("role IN ('user', 'admin')", name="ck_users_role"),
)


@lru_cache(maxsize=1)
def get_engine():
    url = sa.make_url(os.environ["DATABASE_URL"])
    return sa.create_engine(url.set(drivername="postgresql+psycopg"), hide_parameters=True)
