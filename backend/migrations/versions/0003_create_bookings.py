"""Create the bookings table."""

import sqlalchemy as sa
from alembic import op


revision = "0003_create_bookings"
down_revision = "0002_create_events"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "bookings",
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


def downgrade() -> None:
    op.drop_table("bookings")
