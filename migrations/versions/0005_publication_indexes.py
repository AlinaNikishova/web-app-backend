"""Индексы для фильтров и сортировки списка публикаций."""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("ix_publications_author_id", "publications", ["author_id"])
    op.create_index("ix_publications_created_at", "publications", ["created_at"])
    op.create_index("ix_publications_status", "publications", ["status"])


def downgrade() -> None:
    op.drop_index("ix_publications_status", "publications")
    op.drop_index("ix_publications_created_at", "publications")
    op.drop_index("ix_publications_author_id", "publications")
