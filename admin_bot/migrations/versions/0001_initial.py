"""Initial schema (as previously created by Base.metadata.create_all)

Revision ID: 0001
Revises:
Create Date: 2026-11-09
"""
from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("template_id", sa.String(50), nullable=True),
        sa.Column("category", sa.String(50), nullable=False),
        sa.Column("title_ru", sa.String(200), nullable=False),
        sa.Column("title_en", sa.String(200), nullable=False),
        sa.Column("description_ru", sa.Text(), nullable=False),
        sa.Column("description_en", sa.Text(), nullable=False),
        sa.Column("date", sa.String(10), nullable=False),
        sa.Column("time", sa.String(5), nullable=False),
        sa.Column("location_ru", sa.String(200), nullable=False),
        sa.Column("location_en", sa.String(200), nullable=False),
        sa.Column("speaker", sa.String(120), nullable=True),
        sa.Column("stream_url", sa.String(500), nullable=True),
        sa.Column("chat_url", sa.String(500), nullable=True),
        sa.Column("registration_url", sa.String(500), nullable=True),
        sa.Column("image_url", sa.String(500), nullable=True),
        sa.Column("is_template", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_events_date", "events", ["date"])
    op.create_index("ix_events_id", "events", ["id"])

    op.create_table(
        "announcements",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("category", sa.String(50), nullable=False),
        sa.Column("badge_ru", sa.String(50), nullable=False),
        sa.Column("badge_en", sa.String(50), nullable=False),
        sa.Column("title_ru", sa.String(200), nullable=False),
        sa.Column("title_en", sa.String(200), nullable=False),
        sa.Column("text_ru", sa.Text(), nullable=False),
        sa.Column("text_en", sa.Text(), nullable=False),
        sa.Column("action_type", sa.String(50), nullable=False),
        sa.Column("action_url", sa.String(500), nullable=True),
        sa.Column("action_label_ru", sa.String(100), nullable=True),
        sa.Column("action_label_en", sa.String(100), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_announcements_id", "announcements", ["id"])


def downgrade() -> None:
    op.drop_index("ix_announcements_id", table_name="announcements")
    op.drop_table("announcements")
    op.drop_index("ix_events_id", table_name="events")
    op.drop_index("ix_events_date", table_name="events")
    op.drop_table("events")
