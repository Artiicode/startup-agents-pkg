from __future__ import annotations

from typing import List, Optional
from qdrant_client import QdrantClient
from qdrant_client.http import models as qm

from app.settings import settings

def _client() -> QdrantClient:
    return QdrantClient(url=settings.qdrant_url)

def ensure_collection(collection: str, dim: int):
    c = _client()
    existing = {col.name for col in c.get_collections().collections}
    if collection in existing:
        return
    c.create_collection(
        collection_name=collection,
        vectors_config=qm.VectorParams(size=dim, distance=qm.Distance.COSINE),
    )

def upsert_text_embeddings(
    collection: str,
    ids: List[str],
    vectors: List[List[float]],
    payloads: List[dict],
):
    c = _client()
    points = [
        qm.PointStruct(id=ids[i], vector=vectors[i], payload=payloads[i])
        for i in range(len(ids))
    ]
    c.upsert(collection_name=collection, points=points)

def search(
    collection: str,
    query_vector: List[float],
    limit: int = 5,
    filter_: Optional[qm.Filter] = None,
):
    c = _client()
    return c.search(collection_name=collection, query_vector=query_vector, limit=limit, query_filter=filter_)
