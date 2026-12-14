"""USER_LOGIN is the unique identifier; matricule no longer is.

Revision ID: 014_user_login_unique
Revises: 013_sessions_idempotency
Create Date: 2026-12-14
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import context, op

revision = "014_user_login_unique"
down_revision = "013_sessions_idempotency"
branch_labels = None
depends_on = None


def _drop_index(name: str) -> None:
    op.execute(
        f"IF EXISTS (SELECT 1 FROM sys.indexes WHERE name = '{name}' "
        f"AND object_id = OBJECT_ID('users')) DROP INDEX {name} ON users"
    )


def upgrade() -> None:
    if not context.is_offline_mode():
        duplicates = op.get_bind().execute(sa.text(
            "SELECT user_login FROM users WHERE user_login IS NOT NULL "
            "GROUP BY user_login HAVING COUNT(*) > 1"
        )).fetchall()
        if duplicates:
            values = ", ".join(str(row[0]) for row in duplicates)
            raise RuntimeError(f"Fix duplicate users.user_login before migrating: {values}")

    _drop_index("ix_users_matricule")
    op.create_index("ix_users_matricule", "users", ["matricule"])
    _drop_index("ix_users_user_login")
    op.execute(
        "CREATE UNIQUE INDEX ix_users_user_login ON users (user_login) "
        "WHERE user_login IS NOT NULL"
    )


def downgrade() -> None:
    _drop_index("ix_users_user_login")
    op.create_index("ix_users_user_login", "users", ["user_login"])
    _drop_index("ix_users_matricule")
    op.execute(
        "CREATE UNIQUE INDEX ix_users_matricule ON users (matricule) "
        "WHERE matricule IS NOT NULL"
    )
