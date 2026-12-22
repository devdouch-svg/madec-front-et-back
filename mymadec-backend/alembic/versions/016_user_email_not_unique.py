"""Several users may share one e-mail address; only USER_LOGIN is unique.

Revision ID: 016_user_email_not_unique
Revises: 015_saved_cards
Create Date: 2026-12-22
"""
from __future__ import annotations

from alembic import op

revision = "016_user_email_not_unique"
down_revision = "015_saved_cards"
branch_labels = None
depends_on = None


def _drop_index() -> None:
    op.execute(
        "IF EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_users_email' "
        "AND object_id = OBJECT_ID('users')) DROP INDEX ix_users_email ON users"
    )


def upgrade() -> None:
    _drop_index()
    op.create_index("ix_users_email", "users", ["email"])


def downgrade() -> None:
    # Fails if two users already share an address.
    _drop_index()
    op.execute("CREATE UNIQUE INDEX ix_users_email ON users (email) WHERE email IS NOT NULL")
