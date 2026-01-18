from __future__ import annotations

from qdrant_client import QdrantClient
from qdrant_client.http import models as qmodels

from app.config import Settings


def get_qdrant_client(settings: Settings) -> QdrantClient:
    return QdrantClient(url=settings.qdrant_url)


def qdrant_is_healthy(settings: Settings) -> bool:
    client = get_qdrant_client(settings)
    try:
        client.get_collections()
        return True
    except Exception:
        return False


def collection_exists(settings: Settings) -> bool:
    client = get_qdrant_client(settings)
    collections = client.get_collections().collections
    return any(c.name == settings.qdrant_collection for c in collections)


def delete_repo_chunks(settings: Settings, repo_name: str) -> None:
    if not collection_exists(settings):
        return
    client = get_qdrant_client(settings)
    client.delete(
        collection_name=settings.qdrant_collection,
        points_selector=qmodels.FilterSelector(
            filter=qmodels.Filter(
                must=[
                    qmodels.FieldCondition(
                        key="repo",
                        match=qmodels.MatchValue(value=repo_name),
                    )
                ]
            )
        ),
    )


def ensure_collection(settings: Settings, vector_size: int) -> None:
    client = get_qdrant_client(settings)
    existing = client.get_collections().collections
    names = {c.name for c in existing}
    if settings.qdrant_collection in names:
        return

    client.create_collection(
        collection_name=settings.qdrant_collection,
        vectors_config=qmodels.VectorParams(
            size=vector_size, distance=qmodels.Distance.COSINE
        ),
    )

