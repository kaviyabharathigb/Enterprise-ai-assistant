from app.core.config import Settings, get_settings
from app.integrations.vector.chroma_store import ChromaVectorStore
from app.integrations.vector.pgvector_store import PgVectorStore


def get_vector_store(settings: Settings | None = None):
    configured = settings or get_settings()
    if configured.vector_backend == "pgvector":
        return PgVectorStore(configured)
    return ChromaVectorStore(configured)


vector_store = get_vector_store()
