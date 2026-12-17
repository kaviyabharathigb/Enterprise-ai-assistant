"""Persist RAG citations with assistant messages.

Revision ID: 0003_message_sources
Revises: 0002_documents
Create Date: 2026-12-16
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0003_message_sources"
down_revision: Union[str, None] = "0002_documents"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "messages",
        sa.Column("sources", sa.JSON(), server_default="[]", nullable=False),
    )
    op.alter_column("messages", "sources", server_default=None)


def downgrade() -> None:
    op.drop_column("messages", "sources")
