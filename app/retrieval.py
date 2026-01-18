from __future__ import annotations

import pickle
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from rank_bm25 import BM25Okapi
from qdrant_client.http import models as qmodels

from app.config import Settings

try:
    from sentence_transformers import CrossEncoder
except Exception:  # pragma: no cover - optional
    CrossEncoder = None
from app.qdrant_store import get_qdrant_client, collection_exists


@dataclass
class RetrievedChunk:
    content: str
    score: float
    metadata: dict[str, Any]


class BM25Index:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._bm25: BM25Okapi | None = None
        self._doc_ids: list[str] = []
        self._docs: list[str] = []
        self._metadatas: list[dict[str, Any]] = []

    def build(self, docs: list[dict[str, Any]]) -> None:
        self._docs = [d["content"] for d in docs]
        self._doc_ids = [d["id"] for d in docs]
        self._metadatas = [d.get("metadata", {}) for d in docs]
        tokenized = [doc.split() for doc in self._docs]
        self._bm25 = BM25Okapi(tokenized) if tokenized else None
        self.save()

    def save(self) -> None:
        if not self.settings.bm25_index_path:
            return
        with open(self.settings.bm25_index_path, "wb") as f:
            pickle.dump((self._bm25, self._doc_ids, self._docs, self._metadatas), f)

    def load(self) -> None:
        try:
            with open(self.settings.bm25_index_path, "rb") as f:
                self._bm25, self._doc_ids, self._docs, self._metadatas = pickle.load(f)
        except FileNotFoundError:
            self._bm25 = None
            self._doc_ids = []
            self._docs = []
            self._metadatas = []

    def query(
        self, query: str, top_k: int, filters: dict[str, Any] | None = None
    ) -> list[tuple[str, float]]:
        if not self._bm25:
            return []
        scores = self._bm25.get_scores(query.split())
        ranked = sorted(
            enumerate(scores), key=lambda x: x[1], reverse=True
        )
        results = []
        for idx, score in ranked:
            if _passes_filters(self._metadatas[idx], filters):
                results.append((self._doc_ids[idx], float(score)))
            if len(results) >= top_k:
                break
        return results


def load_all_chunks(settings: Settings) -> list[dict[str, Any]]:
    if not collection_exists(settings):
        return []
    client = get_qdrant_client(settings)
    records = []
    scroll_offset = None
    while True:
        points, scroll_offset = client.scroll(
            collection_name=settings.qdrant_collection,
            with_payload=True,
            with_vectors=False,
            limit=256,
            offset=scroll_offset,
        )
        for p in points:
            records.append(
                {
                    "id": str(p.id),
                    "content": p.payload.get("content"),
                    "metadata": p.payload,
                }
            )
        if scroll_offset is None:
            break
    return records


def hybrid_retrieve(
    settings: Settings,
    query: str,
    query_vector: list[float],
    bm25_index: BM25Index,
    filters: dict[str, Any] | None = None,
    bm25_top_k: int | None = None,
    vector_top_k: int | None = None,
    rerank_top_k: int | None = None,
) -> list[RetrievedChunk]:
    if not collection_exists(settings):
        return []
    client = get_qdrant_client(settings)

    bm25_limit = bm25_top_k or settings.bm25_top_k
    vector_limit = vector_top_k or settings.vector_top_k
    rerank_limit = rerank_top_k or settings.rerank_top_k

    bm25_hits = bm25_index.query(query, bm25_limit, filters)

    qdrant_filter = _build_qdrant_filter(filters)
    vector_hits = client.search(
        collection_name=settings.qdrant_collection,
        query_vector=query_vector,
        limit=vector_limit,
        with_payload=True,
        query_filter=qdrant_filter,
    )

    results: dict[str, RetrievedChunk] = {}
    for doc_id, score in bm25_hits:
        if doc_id not in results:
            results[doc_id] = RetrievedChunk(content="", score=float(score), metadata={})

    for hit in vector_hits:
        doc_id = str(hit.id)
        metadata = hit.payload or {}
        content = metadata.get("content", "")
        score = float(hit.score)
        if doc_id in results:
            results[doc_id].score += score
            if not results[doc_id].content:
                results[doc_id].content = content
                results[doc_id].metadata = metadata
        else:
            results[doc_id] = RetrievedChunk(
                content=content, score=score, metadata=metadata
            )

    filtered = [
        r for r in results.values() if _passes_filters(r.metadata, filters)
    ]
    for item in filtered:
        item.score += _path_boost(item.metadata, settings)
    ranked = sorted(filtered, key=lambda r: r.score, reverse=True)
    reranked = _rerank_with_cross_encoder(query, ranked, settings)
    diversified = _apply_diversity(reranked, settings)
    return diversified[:rerank_limit]


def _build_qdrant_filter(filters: dict[str, Any] | None):
    if not filters:
        return None
    must = []
    if filters.get("repo"):
        must.append(
            qmodels.FieldCondition(
                key="repo",
                match=qmodels.MatchValue(value=filters["repo"]),
            )
        )
    if filters.get("lang"):
        must.append(
            qmodels.FieldCondition(
                key="lang",
                match=qmodels.MatchValue(value=filters["lang"]),
            )
        )
    if not must:
        return None
    return qmodels.Filter(must=must)


def _passes_filters(metadata: dict[str, Any], filters: dict[str, Any] | None) -> bool:
    if not filters:
        return True
    if filters.get("repo") and metadata.get("repo") != filters["repo"]:
        return False
    if filters.get("lang") and metadata.get("lang") != filters["lang"]:
        return False
    path_prefix = filters.get("path_prefix")
    if path_prefix:
        path = metadata.get("path", "")
        path_rel = metadata.get("path_rel", "")
        if not (path.startswith(path_prefix) or path_rel.startswith(path_prefix)):
            return False
    return True


def _path_boost(metadata: dict[str, Any], settings: Settings) -> float:
    path_rel = (metadata.get("path_rel") or "").lstrip("/")
    if not path_rel:
        return 0.0
    for prefix in settings.boosted_dirs:
        normalized = prefix.strip("/").lower()
        if not normalized:
            continue
        if path_rel.lower().startswith(normalized + "/") or path_rel.lower() == normalized:
            return 0.15
    return 0.0


@lru_cache(maxsize=1)
def _get_reranker(model_name: str):
    if not model_name or CrossEncoder is None:
        return None
    return CrossEncoder(model_name)


def _rerank_with_cross_encoder(
    query: str, candidates: list[RetrievedChunk], settings: Settings
) -> list[RetrievedChunk]:
    if not settings.reranker_enabled or not settings.reranker_model:
        return candidates
    reranker = _get_reranker(settings.reranker_model)
    if reranker is None:
        return candidates
    pairs = [(query, c.content or "") for c in candidates]
    try:
        scores = reranker.predict(pairs)
    except Exception:
        return candidates
    reranked = list(candidates)
    for item, score in zip(reranked, scores):
        item.score = float(score)
    return sorted(reranked, key=lambda r: r.score, reverse=True)


def _apply_diversity(
    candidates: list[RetrievedChunk], settings: Settings
) -> list[RetrievedChunk]:
    if settings.max_chunks_per_file <= 0:
        return candidates
    counts: dict[str, int] = {}
    results: list[RetrievedChunk] = []
    for item in candidates:
        path = item.metadata.get("path_rel") or item.metadata.get("path") or ""
        counts.setdefault(path, 0)
        if counts[path] >= settings.max_chunks_per_file:
            continue
        counts[path] += 1
        results.append(item)
    return results

