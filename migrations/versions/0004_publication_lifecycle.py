"""Статус, дата выхода, просмотры и мягкое удаление публикаций."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("publications") as batch:
        batch.add_column(
            sa.Column("status", sa.String(20), nullable=False, server_default="draft")
        )
        batch.add_column(sa.Column("published_at", sa.DateTime(timezone=True)))
        batch.add_column(
            sa.Column("views", sa.Integer(), nullable=False, server_default="0")
        )
        batch.add_column(
            sa.Column(
                "is_active", sa.Boolean(), nullable=False, server_default=sa.true()
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("publications") as batch:
        batch.drop_column("is_active")
        batch.drop_column("views")
        batch.drop_column("published_at")
        batch.drop_column("status")
