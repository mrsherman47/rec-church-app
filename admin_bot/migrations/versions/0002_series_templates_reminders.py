"""Recurring series, DB templates, bot subscribers and reminders

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-09
"""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "event_series",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("template_id", sa.String(50), nullable=True),
        sa.Column("category", sa.String(50), nullable=False),
        sa.Column("title_ru", sa.String(200), nullable=False),
        sa.Column("title_en", sa.String(200), nullable=False),
        sa.Column("description_ru", sa.Text(), nullable=False),
        sa.Column("description_en", sa.Text(), nullable=False),
        sa.Column("location_ru", sa.String(200), nullable=False),
        sa.Column("location_en", sa.String(200), nullable=False),
        sa.Column("speaker", sa.String(120), nullable=True),
        sa.Column("stream_url", sa.String(500), nullable=True),
        sa.Column("chat_url", sa.String(500), nullable=True),
        sa.Column("registration_url", sa.String(500), nullable=True),
        sa.Column("image_url", sa.String(500), nullable=True),
        sa.Column("weekday", sa.Integer(), nullable=False),
        sa.Column("time", sa.String(5), nullable=False),
        sa.Column("start_date", sa.String(10), nullable=False),
        sa.Column("end_date", sa.String(10), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )

    with op.batch_alter_table("events") as batch_op:
        batch_op.add_column(sa.Column("series_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("occurrence_date", sa.String(10), nullable=True))
        batch_op.add_column(sa.Column("is_cancelled", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch_op.add_column(sa.Column("is_customized", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch_op.drop_column("is_template")
        batch_op.create_foreign_key(
            "fk_events_series_id", "event_series", ["series_id"], ["id"], ondelete="SET NULL"
        )
        batch_op.create_unique_constraint("uq_events_series_occurrence", ["series_id", "occurrence_date"])

    op.create_table(
        "event_templates",
        sa.Column("id", sa.String(50), nullable=False),
        sa.Column("category", sa.String(50), nullable=False),
        sa.Column("title_ru", sa.String(200), nullable=False),
        sa.Column("title_en", sa.String(200), nullable=False),
        sa.Column("description_ru", sa.Text(), nullable=False),
        sa.Column("description_en", sa.Text(), nullable=False),
        sa.Column("default_time", sa.String(5), nullable=False),
        sa.Column("location_ru", sa.String(200), nullable=False),
        sa.Column("location_en", sa.String(200), nullable=False),
        sa.Column("speaker", sa.String(120), nullable=True),
        sa.Column("chat_url", sa.String(500), nullable=True),
        sa.Column("stream_url", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "subscribers",
        sa.Column("chat_id", sa.BigInteger(), autoincrement=False, nullable=False),
        sa.Column("language", sa.String(5), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("chat_id"),
    )

    op.create_table(
        "sent_reminders",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("event_id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["event_id"], ["events.id"], name="fk_sent_reminders_event_id", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("event_id", "kind", name="uq_sent_reminders_event_kind"),
    )


def downgrade() -> None:
    op.drop_table("sent_reminders")
    op.drop_table("subscribers")
    op.drop_table("event_templates")
    with op.batch_alter_table("events") as batch_op:
        batch_op.drop_constraint("uq_events_series_occurrence", type_="unique")
        batch_op.drop_constraint("fk_events_series_id", type_="foreignkey")
        batch_op.add_column(sa.Column("is_template", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch_op.drop_column("is_customized")
        batch_op.drop_column("is_cancelled")
        batch_op.drop_column("occurrence_date")
        batch_op.drop_column("series_id")
    op.drop_table("event_series")
