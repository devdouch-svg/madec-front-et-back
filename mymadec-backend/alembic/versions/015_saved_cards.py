"""Saved cards (label, brand, last four digits only).

Revision ID: 015_saved_cards
Revises: 014_user_login_unique
Create Date: 2026-12-15
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "015_saved_cards"
down_revision = "014_user_login_unique"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "saved_cards",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "user_id", sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column("label", sa.String(length=60), nullable=False),
        sa.Column("last4", sa.String(length=4), nullable=False),
        sa.Column("brand", sa.String(length=20), nullable=False, server_default="other"),
        sa.Column("expiry_month", sa.Integer(), nullable=True),
        sa.Column("expiry_year", sa.Integer(), nullable=True),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_saved_cards_user_id", "saved_cards", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_saved_cards_user_id", table_name="saved_cards")
    op.drop_table("saved_cards")
