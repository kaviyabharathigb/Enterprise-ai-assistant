"""Build the pgvector index from already-ingested document text chunks."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_engine
from app.integrations.vector.pgvector_store import PgVectorStore
from app.models.document import Document


def main() -> None:
    settings = get_settings()
    if settings.database_url is None:
        raise RuntimeError("DATABASE_URL must be configured")
    if settings.vector_backend != "pgvector":
        raise RuntimeError("Set VECTOR_BACKEND=pgvector before reindexing")

    engine = get_engine(settings.database_url.get_secret_value())
    store = PgVectorStore(settings)
    indexed = 0
    with Session(engine, expire_on_commit=False) as session:
        documents = session.scalars(
            select(Document).where(Document.status == "ready").order_by(Document.uploaded_at)
        ).all()
        for document in documents:
            chunks = [chunk.content for chunk in document.chunks]
            if chunks:
                store.add_document(session, document.id, document.filename, chunks)
                session.commit()
                indexed += len(chunks)
    print(f"Indexed {indexed} chunks from {len(documents)} ready documents.")


if __name__ == "__main__":
    main()
