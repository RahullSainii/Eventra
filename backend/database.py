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

events = sa.Table(
    "events",
    metadata,
    sa.Column("id", sa.Uuid, primary_key=True),
    sa.Column("event_code", sa.Text, nullable=False, unique=True),
    sa.Column("name", sa.Text, nullable=False),
    sa.Column("venue", sa.Text, nullable=False),
    sa.Column("category", sa.Text, nullable=False),
    sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("ticket_price", sa.Numeric(12, 2), nullable=False),
    sa.Column("seats_available", sa.Integer, nullable=False),
    sa.CheckConstraint("ticket_price >= 0", name="ck_events_price_nonnegative"),
    sa.CheckConstraint("seats_available >= 0", name="ck_events_seats_nonnegative"),
)

bookings = sa.Table(
    "bookings",
    metadata,
    sa.Column("id", sa.Uuid, primary_key=True),
    sa.Column("user_id", sa.Uuid, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
    sa.Column("event_id", sa.Uuid, sa.ForeignKey("events.id", ondelete="RESTRICT"), nullable=False),
    sa.Column("tickets", sa.Integer, nullable=False),
    sa.Column("total_price", sa.Numeric(22, 2), nullable=False),
    sa.Column("booked_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("status", sa.Text, nullable=False),
    sa.CheckConstraint("tickets > 0", name="ck_bookings_tickets_positive"),
    sa.CheckConstraint("total_price >= 0", name="ck_bookings_total_nonnegative"),
    sa.CheckConstraint("status IN ('confirmed', 'cancelled')", name="ck_bookings_status"),
)


@lru_cache(maxsize=1)
def get_engine():
    url = sa.make_url(os.environ["DATABASE_URL"])
    return sa.create_engine(url.set(drivername="postgresql+psycopg"), hide_parameters=True)
