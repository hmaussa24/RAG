from __future__ import annotations

import os
import time
import threading
import re
from typing import Any

from fastapi import FastAPI, HTTPException, BackgroundTasks, Request
from fastapi.middleware.cors import CORSMiddleware

from app.cache import SQLiteCache
from app.config import get_settings, Settings
from app.embeddings import EmbeddingsClient
from app.llm import ClaudeClient
from app.models import (
    AskRequest,
    AskResponse,
    IngestRequest,
    IngestResponse,
    ReposResponse,
    ReposDetailsResponse,
    RepoDetailItem,
    ReindexResponse,
    StatsResponse,
    ChunksResponse,
    ChunkItem,
    ChunkDetailResponse,
    LocalReposResponse,
    IngestLocalRequest,
    IngestLocalResponse,
    JobStatusResponse,
    JobsErrorsResponse,
    JobErrorItem,
    JobsListResponse,
    ChatHistoryResponse,
    ChatHistoryItem,
    RetrievalMetricsResponse,
    RetrievalMetricItem,
    DebugRetrieveResponse,
)
from app.prompts import build_prompt
from app.retrieval import (
    BM25Index,
    hybrid_retrieve,
    RetrievedChunk,
    load_all_chunks,
    _build_qdrant_filter,
    _passes_filters,
)
from app.utils import sha256_text
from app.git_sync import sync_repo
from app.ingest import ingest_repo
from app.qdrant_store import (
    qdrant_is_healthy,
    get_qdrant_client,
    collection_exists,
    delete_repo_chunks,
)
from qdrant_client.http import models as qmodels

settings = get_settings()
app = FastAPI(title="RAG Local")

JOBS: dict[str, dict] = {}
RATE_LIMIT: dict[str, list[float]] = {}

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    if not settings.rate_limit_enabled:
        return await call_next(request)
    client_ip = request.client.host if request.client else "unknown"
    now = time.time()
    window = settings.rate_limit_window_seconds
    max_requests = settings.rate_limit_max_requests
    timestamps = RATE_LIMIT.get(client_ip, [])
    timestamps = [t for t in timestamps if now - t < window]
    if len(timestamps) >= max_requests:
        raise HTTPException(status_code=429, detail="Rate limit excedido")
    timestamps.append(now)
    RATE_LIMIT[client_ip] = timestamps
    return await call_next(request)

def _scheduled_reindex_loop() -> None:
    while True:
        time.sleep(settings.scheduled_reindex_interval_sec)
        try:
            bm25_index.build(load_all_chunks(settings))
        except Exception:
            continue


bm25_index = BM25Index(settings)
bm25_index.load()

if settings.scheduled_reindex_enabled:
    threading.Thread(target=_scheduled_reindex_loop, daemon=True).start()

cache = SQLiteCache(os.path.join(settings.data_dir, "cache.db"))
embeddings = EmbeddingsClient(settings)
def _get_llm() -> ClaudeClient:
    return ClaudeClient(settings)


def _create_job(repo_path: str | None = None) -> str:
    job_id = sha256_text(f"{repo_path}-{os.urandom(8).hex()}")
    JOBS[job_id] = {
        "id": job_id,
        "status": "queued",
        "stage": None,
        "repo_path": repo_path,
        "processed_files": 0,
        "total_files": 0,
        "chunks_indexados": 0,
        "error": None,
        "started_at": None,
        "finished_at": None,
    }
    cache.set_job(job_id, JOBS[job_id])
    return job_id


def _update_job(job_id: str, **updates) -> None:
    if job_id not in JOBS:
        return
    JOBS[job_id].update(updates)
    cache.set_job(job_id, JOBS[job_id])


def _run_ingest_job(
    job_id: str, repo_input: str, is_local_name: bool, force_reindex: bool = False
) -> None:
    _update_job(job_id, status="running", started_at=_now_iso())
    repo_path = None
    try:
        if is_local_name:
            root = settings.local_repos_root
            candidate = os.path.abspath(os.path.join(root, repo_input))
            root_abs = os.path.abspath(root)
            if not candidate.startswith(root_abs + os.path.sep):
                raise ValueError("Ruta fuera de LOCAL_REPOS_ROOT")
            if not os.path.isdir(candidate):
                raise ValueError("Repo local no encontrado")
            repo_path = candidate
        else:
            repo_path = sync_repo(repo_input, settings.repos_dir)

        _update_job(job_id, repo_path=repo_path)

        def progress_cb(processed: int, total: int, stage: str) -> None:
            _update_job(
                job_id,
                processed_files=processed,
                total_files=total,
                stage=stage,
            )

        chunks = ingest_repo(
            repo_path, settings, progress_cb=progress_cb, force_reindex=force_reindex
        )
        if chunks == -1:
            _update_job(
                job_id,
                status="completed",
                stage="completed",
                chunks_indexados=0,
                finished_at=_now_iso(),
            )
            return
        if chunks == 0:
            message = (
                "No se generaron chunks. Revisa CHUNK_MIN_TOKENS o las extensiones "
                "permitidas (ALLOWED_EXTENSIONS)."
            )
            _log_job_error(job_id, repo_path, Exception(message))
            _update_job(
                job_id,
                status="failed",
                stage="no_chunks",
                chunks_indexados=0,
                error=message,
                finished_at=_now_iso(),
            )
            return

        bm25_index.build(load_all_chunks(settings))
        _update_job(
            job_id,
            status="completed",
            stage="completed",
            chunks_indexados=chunks,
            finished_at=_now_iso(),
        )
    except Exception as exc:
        _log_job_error(job_id, repo_path, exc)
        if repo_path:
            repo_name = os.path.basename(repo_path)
            try:
                delete_repo_chunks(settings, repo_name)
            except Exception as cleanup_exc:
                _update_job(
                    job_id,
                    error=f"{exc} | Cleanup error: {cleanup_exc}",
                )
                _update_job(
                    job_id,
                    status="failed",
                    stage="failed",
                    finished_at=_now_iso(),
                )
                return
        _update_job(
            job_id,
            status="failed",
            stage="failed",
            error=str(exc),
            finished_at=_now_iso(),
        )


def _log_job_error(job_id: str, repo_path: str | None, exc: Exception) -> None:
    try:
        os.makedirs(settings.data_dir, exist_ok=True)
        log_path = os.path.join(settings.data_dir, "jobs_errors.log")
        with open(log_path, "a", encoding="utf-8") as log_file:
            log_file.write(
                f"[{_now_iso()}] job={job_id} repo={repo_path or '-'} error={exc}\n"
            )
    except Exception:
        # Evita romper el flujo por fallos de logging
        return


def _now_iso() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat()


@app.post("/ask", response_model=AskResponse)
def ask(request: AskRequest) -> AskResponse:
    retrieval_query = _expand_query_for_retrieval(request.question)
    query_vector = embeddings.embed_texts([retrieval_query])[0]
    filters = request.filters.model_dump() if request.filters else {}
    path_hint = _extract_path_hint(request.question)
    if path_hint and not filters.get("path_prefix"):
        filters["path_prefix"] = path_hint
    bm25_k, vector_k, rerank_k = _dynamic_topk(request.question, settings)
    hits = _retrieve_with_path_hint(
        retrieval_query,
        query_vector,
        filters,
        bm25_k,
        vector_k,
        rerank_k,
    )

    expanded_hits = _expand_symbol_context(hits, filters, settings)
    expanded_hits = _expand_dependency_context(expanded_hits, filters, settings)
    expanded_hits = _expand_summary_context(expanded_hits, filters, settings)
    context_chunks = _build_context_chunks(expanded_hits, settings)
    if settings.strict_mode_enabled and len(context_chunks) < settings.min_context_chunks:
        return AskResponse(
            answer="No hay suficiente informacion en el repositorio para responder.",
            sources=[],
            confidence=0.0,
            used_chunks=0,
        )

    chunk_hash = sha256_text("".join(context_chunks))
    filters_key = sha256_text(str(filters)) if filters else "nofilters"
    cache_key = sha256_text(f"{request.question}:{filters_key}:{chunk_hash}")
    cached = cache.get_response(cache_key)
    sources = [h.metadata for h in expanded_hits[: settings.max_context_chunks]]
    repo_key = (filters or {}).get("repo") or "__all__"
    if cached:
        cache.add_retrieval_metric(
            {
                "ts": _now_iso(),
                "question": request.question,
                "query_tokens": len(request.question.split()),
                "repo": (filters or {}).get("repo"),
                "bm25_top_k": bm25_k,
                "vector_top_k": vector_k,
                "rerank_top_k": rerank_k,
                "bm25_hits": min(settings.bm25_top_k, len(hits)),
                "vector_hits": min(settings.vector_top_k, len(hits)),
                "final_hits": len(sources),
                "cache_hit": True,
            }
        )
        cache.add_chat_entry(
            repo_key,
            {
                "at": _now_iso(),
                "question": request.question,
                "answer": cached,
                "filters": filters,
                "sources": sources,
            },
        )
        return AskResponse(
            answer=cached,
            sources=sources,
            confidence=_confidence_score(sources, settings),
            used_chunks=len(context_chunks),
        )

    prompt = build_prompt(
        context_chunks,
        request.question,
        max_context_chars=settings.prompt_compression_max_chars,
        compress=settings.prompt_compression_enabled,
        sanitize=settings.sanitize_prompt_enabled,
    )
    answer = _get_llm().ask(prompt)
    cache.set_response(cache_key, answer)
    cache.add_retrieval_metric(
        {
            "ts": _now_iso(),
            "question": request.question,
            "query_tokens": len(request.question.split()),
            "repo": (filters or {}).get("repo"),
                "bm25_top_k": bm25_k,
                "vector_top_k": vector_k,
                "rerank_top_k": rerank_k,
            "bm25_hits": min(settings.bm25_top_k, len(hits)),
            "vector_hits": min(settings.vector_top_k, len(hits)),
            "final_hits": len(sources),
            "cache_hit": False,
        }
    )
    cache.add_chat_entry(
        repo_key,
        {
            "at": _now_iso(),
            "question": request.question,
            "answer": answer,
            "filters": filters,
            "sources": sources,
        },
    )

    return AskResponse(
        answer=answer,
        sources=sources,
        confidence=_confidence_score(sources, settings),
        used_chunks=len(context_chunks),
    )


def _build_context_chunks(
    hits: list[RetrievedChunk], settings: Settings
) -> list[str]:
    seen_hashes: set[str] = set()
    grouped: dict[str, list[RetrievedChunk]] = {}
    order: list[str] = []

    for hit in hits:
        metadata = hit.metadata or {}
        content_hash = metadata.get("content_hash")
        if content_hash and content_hash in seen_hashes:
            continue
        if content_hash:
            seen_hashes.add(content_hash)
        path_key = metadata.get("path_rel") or metadata.get("path") or "unknown"
        if path_key not in grouped:
            grouped[path_key] = []
            order.append(path_key)
        grouped[path_key].append(hit)

    packed: list[str] = []
    for path_key in order:
        chunks = grouped[path_key]
        chunks.sort(
            key=lambda h: (
                h.metadata.get("chunk_index", 0),
                h.metadata.get("path", ""),
            )
        )
        for chunk in chunks:
            if chunk.content:
                packed.append(chunk.content)
            if len(packed) >= settings.max_context_chunks:
                return packed
    return packed


def _expand_symbol_context(
    hits: list[RetrievedChunk],
    filters: dict[str, Any] | None,
    settings: Settings,
) -> list[RetrievedChunk]:
    if not settings.symbol_expansion_enabled:
        return hits
    if not collection_exists(settings):
        return hits
    client = get_qdrant_client(settings)
    repo = (filters or {}).get("repo")
    seen_ids = {h.metadata.get("id") for h in hits if h.metadata.get("id")}
    expanded = list(hits)
    added = 0
    symbols = []
    for h in hits:
        symbol = (h.metadata or {}).get("symbol")
        if symbol and symbol not in symbols:
            symbols.append(symbol)
    for symbol in symbols:
        must = [qmodels.FieldCondition(key="symbol", match=qmodels.MatchValue(value=symbol))]
        if repo:
            must.append(
                qmodels.FieldCondition(
                    key="repo", match=qmodels.MatchValue(value=repo)
                )
            )
        points, _ = client.scroll(
            collection_name=settings.qdrant_collection,
            with_payload=True,
            with_vectors=False,
            limit=settings.symbol_expansion_limit,
            scroll_filter=qmodels.Filter(must=must),
        )
        for p in points:
            pid = str(p.id)
            if pid in seen_ids:
                continue
            seen_ids.add(pid)
            metadata = p.payload or {}
            expanded.append(
                RetrievedChunk(
                    content=metadata.get("content", ""),
                    score=0.0,
                    metadata=metadata,
                )
            )
            added += 1
            if added >= settings.symbol_expansion_limit:
                return expanded
    return expanded


def _expand_summary_context(
    hits: list[RetrievedChunk],
    filters: dict[str, Any] | None,
    settings: Settings,
) -> list[RetrievedChunk]:
    if not settings.summary_enabled:
        return hits
    repo = (filters or {}).get("repo")
    expanded = list(hits)
    added = 0
    seen_ids = {h.metadata.get("id") for h in hits if h.metadata.get("id")}
    for hit in hits:
        metadata = hit.metadata or {}
        if metadata.get("is_summary"):
            continue
        rel_path = metadata.get("path_rel") or metadata.get("path")
        if not rel_path:
            continue
        cached = cache.get_file_summary(rel_path)
        if not cached:
            continue
        _, summary_text = cached
        summary_id = sha256_text(f"summary:{rel_path}")
        if summary_id in seen_ids:
            continue
        summary_payload = {
            "id": summary_id,
            "content": summary_text,
            "path": metadata.get("path"),
            "path_rel": rel_path,
            "repo": repo or metadata.get("repo"),
            "lang": metadata.get("lang"),
            "symbol": metadata.get("symbol"),
            "is_summary": True,
        }
        expanded.append(
            RetrievedChunk(
                content=summary_text,
                score=0.0,
                metadata=summary_payload,
            )
        )
        added += 1
        if added >= settings.symbol_expansion_limit:
            break
    return expanded


def _expand_dependency_context(
    hits: list[RetrievedChunk],
    filters: dict[str, Any] | None,
    settings: Settings,
) -> list[RetrievedChunk]:
    if not settings.dep_graph_enabled:
        return hits
    if not collection_exists(settings):
        return hits
    repo = (filters or {}).get("repo")
    if not repo:
        return hits
    client = get_qdrant_client(settings)
    expanded = list(hits)
    seen_ids = {h.metadata.get("id") for h in hits if h.metadata.get("id")}
    added_files = 0
    added_chunks = 0

    for hit in hits:
        path_rel = (hit.metadata or {}).get("path_rel")
        if not path_rel:
            continue
        deps = cache.get_file_deps(repo, path_rel)
        for dep in deps:
            if added_files >= settings.dep_graph_max_files:
                return expanded
            points, _ = client.scroll(
                collection_name=settings.qdrant_collection,
                with_payload=True,
                with_vectors=False,
                limit=settings.dep_graph_max_chunks,
                scroll_filter=qmodels.Filter(
                    must=[
                        qmodels.FieldCondition(
                            key="repo", match=qmodels.MatchValue(value=repo)
                        ),
                        qmodels.FieldCondition(
                            key="path_rel", match=qmodels.MatchValue(value=dep)
                        ),
                    ]
                ),
            )
            if not points:
                continue
            added_files += 1
            for p in points:
                pid = str(p.id)
                if pid in seen_ids:
                    continue
                seen_ids.add(pid)
                metadata = p.payload or {}
                expanded.append(
                    RetrievedChunk(
                        content=metadata.get("content", ""),
                        score=0.0,
                        metadata=metadata,
                    )
                )
                added_chunks += 1
                if added_chunks >= settings.dep_graph_max_chunks:
                    return expanded
    return expanded


@app.get("/chat/history", response_model=ChatHistoryResponse)
def chat_history(repo: str | None = None, limit: int = 50) -> ChatHistoryResponse:
    repo_key = repo or "__all__"
    items = cache.list_chat_history(repo_key, limit=limit)
    return ChatHistoryResponse(items=items)


@app.get("/metrics/retrieval", response_model=RetrievalMetricsResponse)
def retrieval_metrics(limit: int = 200) -> RetrievalMetricsResponse:
    items = cache.list_retrieval_metrics(limit=limit)
    return RetrievalMetricsResponse(items=items)


@app.post("/debug/retrieve", response_model=DebugRetrieveResponse)
def debug_retrieve(request: AskRequest) -> DebugRetrieveResponse:
    retrieval_query = _expand_query_for_retrieval(request.question)
    query_vector = embeddings.embed_texts([retrieval_query])[0]
    filters = request.filters.model_dump() if request.filters else {}
    path_hint = _extract_path_hint(request.question)
    if path_hint and not filters.get("path_prefix"):
        filters["path_prefix"] = path_hint
    bm25_k, vector_k, rerank_k = _dynamic_topk(request.question, settings)
    hits = _retrieve_with_path_hint(
        retrieval_query,
        query_vector,
        filters,
        bm25_k,
        vector_k,
        rerank_k,
    )
    expanded_hits = _expand_symbol_context(hits, filters, settings)
    expanded_hits = _expand_dependency_context(expanded_hits, filters, settings)
    expanded_hits = _expand_summary_context(expanded_hits, filters, settings)
    context_chunks = _build_context_chunks(expanded_hits, settings)
    sources = [h.metadata for h in expanded_hits[: settings.max_context_chunks]]
    return DebugRetrieveResponse(
        hits_count=len(expanded_hits),
        used_filters=filters or None,
        sources=sources,
        context_chunks=context_chunks,
    )


def _confidence_score(sources: list[dict], settings: Settings) -> float:
    if not sources:
        return 0.0
    ratio = min(1.0, len(sources) / max(1, settings.max_context_chunks))
    return round(ratio * 0.9 + 0.1, 2)


def _dynamic_topk(question: str, settings: Settings) -> tuple[int, int, int]:
    if not settings.dynamic_topk_enabled:
        return settings.bm25_top_k, settings.vector_top_k, settings.rerank_top_k
    tokens = len(question.split())
    if tokens <= settings.short_query_tokens:
        return (
            settings.short_query_bm25_top_k,
            settings.short_query_vector_top_k,
            settings.short_query_rerank_top_k,
        )
    return (
        settings.long_query_bm25_top_k,
        settings.long_query_vector_top_k,
        settings.long_query_rerank_top_k,
    )


def _extract_path_hint(question: str) -> str | None:
    match = re.findall(
        r"([A-Za-z0-9_./-]+\.(?:dart|py|js|jsx|ts|tsx|md|json|yaml|yml|txt))",
        question,
    )
    if not match:
        return None
    return max(match, key=len)


def _expand_query_for_retrieval(question: str) -> str:
    normalized = question.lower()
    expansions: list[str] = []
    replacements = [
        (["llave publica", "clave publica", "clave pública", "llave pública"], "public key public_key publicKey"),
        (["llave privada", "clave privada", "clave privada", "llave privada"], "private key private_key privateKey"),
        (["crear", "generar", "crear llave", "generar llave"], "create generate"),
        (["firmar", "firma"], "sign signature"),
        (["cifrar", "encriptar", "encryptar", "encryption", "encriptacion", "encriptación"], "encrypt encryption"),
        (["hash", "hashear", "resumen"], "hash digest"),
        (["token", "tokens"], "token jwt"),
        (["autenticacion", "autenticación"], "auth authentication"),
        (["autorizacion", "autorización"], "authorization authorize"),
    ]
    for variants, expansion in replacements:
        if any(v in normalized for v in variants):
            expansions.append(expansion)
    if not expansions:
        return question
    extra = " ".join(sorted(set(" ".join(expansions).split())))
    return f"{question}\n\n{extra}"


def _retrieve_with_path_hint(
    question: str,
    query_vector: list[float],
    filters: dict[str, Any] | None,
    bm25_k: int,
    vector_k: int,
    rerank_k: int,
) -> list[RetrievedChunk]:
    path_prefix = (filters or {}).get("path_prefix")
    repo = (filters or {}).get("repo")
    if path_prefix and _is_file_path(path_prefix) and repo:
        direct_hits = _fetch_file_chunks(repo, path_prefix)
        if direct_hits:
            return direct_hits
    return hybrid_retrieve(
        settings,
        question,
        query_vector,
        bm25_index,
        filters,
        bm25_top_k=bm25_k,
        vector_top_k=vector_k,
        rerank_top_k=rerank_k,
    )


def _is_file_path(path_prefix: str) -> bool:
    return "." in os.path.basename(path_prefix)


def _fetch_file_chunks(repo: str, path_rel: str) -> list[RetrievedChunk]:
    if not collection_exists(settings):
        return []
    client = get_qdrant_client(settings)
    points, _ = client.scroll(
        collection_name=settings.qdrant_collection,
        with_payload=True,
        with_vectors=False,
        limit=settings.max_context_chunks,
        scroll_filter=qmodels.Filter(
            must=[
                qmodels.FieldCondition(
                    key="repo", match=qmodels.MatchValue(value=repo)
                ),
                qmodels.FieldCondition(
                    key="path_rel", match=qmodels.MatchValue(value=path_rel)
                ),
            ]
        ),
    )
    results = []
    for p in points:
        metadata = p.payload or {}
        results.append(
            RetrievedChunk(
                content=metadata.get("content", ""),
                score=1.0,
                metadata=metadata,
            )
        )
    return results


@app.post("/ingest", response_model=IngestResponse)
def ingest(request: IngestRequest, background_tasks: BackgroundTasks) -> IngestResponse:
    os.makedirs(settings.data_dir, exist_ok=True)
    os.makedirs(settings.repos_dir, exist_ok=True)

    if request.repo.startswith(("file://", "File://")):
        raise HTTPException(status_code=400, detail="Usa ruta local sin file://")
    job_id = _create_job()
    background_tasks.add_task(_run_ingest_job, job_id, request.repo, False, request.force)
    return IngestResponse(job_id=job_id, status="queued")


@app.get("/local-repos", response_model=LocalReposResponse)
def list_local_repos() -> LocalReposResponse:
    root = settings.local_repos_root
    if not os.path.isdir(root):
        return LocalReposResponse(root=root, repos=[])
    repos = [
        name
        for name in os.listdir(root)
        if os.path.isdir(os.path.join(root, name))
    ]
    repos.sort()
    return LocalReposResponse(root=root, repos=repos)


@app.post("/ingest-local", response_model=IngestLocalResponse)
def ingest_local(
    request: IngestLocalRequest, background_tasks: BackgroundTasks
) -> IngestLocalResponse:
    root = settings.local_repos_root
    if not os.path.isdir(root):
        raise HTTPException(status_code=400, detail="LOCAL_REPOS_ROOT no existe")

    os.makedirs(settings.data_dir, exist_ok=True)
    os.makedirs(settings.repos_dir, exist_ok=True)

    job_id = _create_job()
    background_tasks.add_task(_run_ingest_job, job_id, request.name, True, request.force)
    return IngestLocalResponse(job_id=job_id, status="queued")


@app.get("/jobs/{job_id}", response_model=JobStatusResponse)
def job_status(job_id: str) -> JobStatusResponse:
    job = JOBS.get(job_id) or cache.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job no encontrado")
    return JobStatusResponse(**job)


@app.get("/jobs", response_model=JobsListResponse)
def list_jobs(limit: int = 50) -> JobsListResponse:
    items = cache.list_jobs(limit=limit)
    return JobsListResponse(items=[JobStatusResponse(**job) for job in items])


@app.get("/jobs/errors", response_model=JobsErrorsResponse)
def jobs_errors() -> JobsErrorsResponse:
    log_path = os.path.join(settings.data_dir, "jobs_errors.log")
    if not os.path.isfile(log_path):
        return JobsErrorsResponse(items=[])
    items: list[JobErrorItem] = []
    with open(log_path, "r", encoding="utf-8") as log_file:
        for line in log_file.readlines()[-200:]:
            line = line.strip()
            if not line.startswith("[") or "]" not in line:
                continue
            ts = line.split("]")[0].lstrip("[")
            rest = line.split("]")[1].strip()
            parts = dict(
                part.split("=", 1) for part in rest.split(" ") if "=" in part
            )
            items.append(
                JobErrorItem(
                    ts=ts,
                    job_id=parts.get("job", "-"),
                    repo_path=parts.get("repo", "-"),
                    error=parts.get("error", ""),
                )
            )
    return JobsErrorsResponse(items=items)


@app.get("/repos", response_model=ReposResponse)
def list_repos() -> ReposResponse:
    if not os.path.isdir(settings.repos_dir) and not collection_exists(settings):
        return ReposResponse(repos=[])
    # Preferir repos desde Qdrant (incluye rutas absolutas fuera de LOCAL_REPOS_ROOT)
    if collection_exists(settings):
        client = get_qdrant_client(settings)
        repos_set = set()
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
                payload = p.payload or {}
                repo = payload.get("repo")
                if repo:
                    repos_set.add(repo)
            if scroll_offset is None:
                break
        repos = sorted(repos_set)
        return ReposResponse(repos=repos)

    repos = [
        name
        for name in os.listdir(settings.repos_dir)
        if os.path.isdir(os.path.join(settings.repos_dir, name))
    ]
    repos.sort()
    return ReposResponse(repos=repos)


@app.get("/repos/details", response_model=ReposDetailsResponse)
def list_repos_details() -> ReposDetailsResponse:
    if not collection_exists(settings):
        return ReposDetailsResponse(items=[])
    client = get_qdrant_client(settings)
    repos_map: dict[str, dict] = {}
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
            payload = p.payload or {}
            repo = payload.get("repo")
            if not repo:
                continue
            entry = repos_map.setdefault(
                repo, {"chunks": 0, "langs": {}, "last_indexed": None}
            )
            entry["chunks"] += 1
            lang = payload.get("lang")
            if lang:
                entry["langs"][lang] = entry["langs"].get(lang, 0) + 1
            updated_at = payload.get("updated_at")
            if updated_at:
                last = entry["last_indexed"]
                if not last or updated_at > last:
                    entry["last_indexed"] = updated_at
        if scroll_offset is None:
            break

    items = [
        RepoDetailItem(
            name=repo,
            chunks=data["chunks"],
            langs=data["langs"],
            last_indexed=data["last_indexed"],
        )
        for repo, data in sorted(repos_map.items())
    ]
    return ReposDetailsResponse(items=items)


@app.post("/reindex", response_model=ReindexResponse)
def reindex() -> ReindexResponse:
    chunks = load_all_chunks(settings)
    bm25_index.build(chunks)
    return ReindexResponse(total_chunks=len(chunks))


@app.get("/health")
def health() -> dict[str, str]:
    return {
        "status": "ok",
        "qdrant": "ok" if qdrant_is_healthy(settings) else "down",
    }


@app.get("/stats", response_model=StatsResponse)
def stats() -> StatsResponse:
    if not collection_exists(settings):
        return StatsResponse(total_chunks=0, repos={}, langs={})
    client = get_qdrant_client(settings)
    repos: dict[str, int] = {}
    langs: dict[str, int] = {}
    total = 0
    scroll_offset = None

    while True:
        points, scroll_offset = client.scroll(
            collection_name=settings.qdrant_collection,
            with_payload=True,
            with_vectors=False,
            limit=256,
            offset=scroll_offset,
        )
        if not points:
            break
        for p in points:
            payload = p.payload or {}
            repo = payload.get("repo")
            lang = payload.get("lang")
            if repo:
                repos[repo] = repos.get(repo, 0) + 1
            if lang:
                langs[lang] = langs.get(lang, 0) + 1
            total += 1
        if scroll_offset is None:
            break

    return StatsResponse(total_chunks=total, repos=repos, langs=langs)


@app.get("/chunks", response_model=ChunksResponse)
def list_chunks(
    repo: str | None = None,
    lang: str | None = None,
    path_prefix: str | None = None,
    limit: int = 50,
    offset: str | None = None,
) -> ChunksResponse:
    if not collection_exists(settings):
        return ChunksResponse(items=[], next_offset=None)
    client = get_qdrant_client(settings)
    filters = {"repo": repo, "lang": lang, "path_prefix": path_prefix}
    qdrant_filter = _build_qdrant_filter(filters)

    points, next_offset = client.scroll(
        collection_name=settings.qdrant_collection,
        with_payload=True,
        with_vectors=False,
        limit=min(limit, 200),
        offset=offset,
        scroll_filter=qdrant_filter,
    )

    items = []
    for p in points:
        payload = p.payload or {}
        if not _passes_filters(payload, filters):
            continue
        content = payload.get("content", "") or ""
        preview = content[:200].replace("\n", " ").strip()
        items.append(
            ChunkItem(
                id=str(p.id),
                repo=payload.get("repo"),
                path=payload.get("path"),
                lang=payload.get("lang"),
                symbol=payload.get("symbol"),
                preview=preview,
            )
        )

    return ChunksResponse(items=items, next_offset=next_offset)


@app.get("/chunks/{chunk_id}", response_model=ChunkDetailResponse)
def get_chunk(chunk_id: str) -> ChunkDetailResponse:
    if not collection_exists(settings):
        raise HTTPException(status_code=404, detail="Coleccion no existe")
    client = get_qdrant_client(settings)
    points = client.retrieve(
        collection_name=settings.qdrant_collection,
        ids=[chunk_id],
        with_payload=True,
        with_vectors=False,
    )
    if not points:
        raise HTTPException(status_code=404, detail="Chunk no encontrado")
    payload = points[0].payload or {}
    return ChunkDetailResponse(
        id=str(points[0].id),
        repo=payload.get("repo"),
        path=payload.get("path"),
        lang=payload.get("lang"),
        symbol=payload.get("symbol"),
        content=payload.get("content"),
    )

