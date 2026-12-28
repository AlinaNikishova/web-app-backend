"""Хеш пароля и роль пользователя."""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.add_column(
            sa.Column(
                "hashed_password", sa.String(255), nullable=False, server_default=""
            )
        )
        batch.add_column(
            sa.Column("role", sa.String(20), nullable=False, server_default="user")
        )


def downgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.drop_column("role")
        batch.drop_column("hashed_password")
