"""Add roles, authentication accounts, and per-user conversation/run ownership.

Revision ID: 0005_auth_and_ownership
Revises: 0004_operations_workflows
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0005_auth_and_ownership"
down_revision: Union[str, None] = "0004_operations_workflows"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), primary_key=True), sa.Column("email", sa.String(320), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(256), nullable=False), sa.Column("role", sa.String(16), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("role IN ('admin', 'user')", name="ck_users_role"),
    )
    op.create_index("ix_users_email_active", "users", ["email", "is_active"])
    op.add_column("conversations", sa.Column("owner_id", sa.Uuid(), nullable=True))
    op.create_foreign_key("fk_conversations_owner_id_users", "conversations", "users", ["owner_id"], ["id"], ondelete="SET NULL")
    op.create_index("ix_conversations_owner_id", "conversations", ["owner_id"])
    op.add_column("agent_runs", sa.Column("owner_id", sa.Uuid(), nullable=True))
    op.create_foreign_key("fk_agent_runs_owner_id_users", "agent_runs", "users", ["owner_id"], ["id"], ondelete="SET NULL")
    op.create_index("ix_agent_runs_owner_id", "agent_runs", ["owner_id"])


def downgrade() -> None:
    op.drop_index("ix_agent_runs_owner_id", table_name="agent_runs")
    op.drop_constraint("fk_agent_runs_owner_id_users", "agent_runs", type_="foreignkey")
    op.drop_column("agent_runs", "owner_id")
    op.drop_index("ix_conversations_owner_id", table_name="conversations")
    op.drop_constraint("fk_conversations_owner_id_users", "conversations", type_="foreignkey")
    op.drop_column("conversations", "owner_id")
    op.drop_index("ix_users_email_active", table_name="users")
    op.drop_table("users")
