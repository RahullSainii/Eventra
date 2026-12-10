"""Create the events table."""

import sqlalchemy as sa
from alembic import op


revision = "0002_create_events"
down_revision = "0001_create_users"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "events",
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


def downgrade() -> None:
    op.drop_table("events")
