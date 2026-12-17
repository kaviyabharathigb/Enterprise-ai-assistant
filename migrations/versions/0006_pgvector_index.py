"""Create a PostgreSQL pgvector index for durable cloud retrieval.

Revision ID: 0006_pgvector_index
Revises: 0005_auth_and_ownership
"""

from typing import Sequence, Union

from alembic import op

revision: str = "0006_pgvector_index"
down_revision: Union[str, None] = "0005_auth_and_ownership"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("""
        CREATE TABLE document_vectors (
            document_id uuid NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
            chunk_index integer NOT NULL,
            embedding vector(384) NOT NULL,
            PRIMARY KEY (document_id, chunk_index)
        )
    """)
    op.execute("""
        CREATE INDEX ix_document_vectors_embedding_hnsw
        ON document_vectors USING hnsw (embedding vector_cosine_ops)
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS document_vectors")
