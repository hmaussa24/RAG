from __future__ import annotations

import os
import uuid
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from qdrant_client.http import models as qmodels

from app.cache import SQLiteCache
from app.chunking import chunk_file
from app.config import Settings
from app.embeddings import EmbeddingsClient
from app.llm import ClaudeClient
from app.qdrant_store import ensure_collection, get_qdrant_client
from app.utils import sha256_text


IGNORED_DIRS = {
    ".git",
    "node_modules",
    "dist",
    "build",
    ".venv",
    "__pycache__",
}

ALLOWED_EXTENSIONS = {".py", ".js", ".jsx", ".ts", ".tsx", ".md", ".txt", ".json", ".dart", ".swift", ".go", ".rust", ".php", ".ruby", ".perl", ".lua", ".sql", ".nosql", "kt"}


def iter_files(repo_path: str, settings: Settings) -> Iterable[str]:
    for root, dirs, files in os.walk(repo_path):
        dirs[:] = [d for d in dirs if d not in IGNORED_DIRS]
        for file in files:
            if settings.index_all_files:
                yield str(Path(root) / file)
                continue
            ext = Path(file).suffix.lower()
            if ext in ALLOWED_EXTENSIONS:
                yield str(Path(root) / file)


def ingest_repo(
    repo_path: str,
    settings: Settings,
    progress_cb: callable | None = None,
    force_reindex: bool | None = None,
) -> int:
    os.makedirs(settings.data_dir, exist_ok=True)
    cache = SQLiteCache(os.path.join(settings.data_dir, "cache.db"))
    embeddings = EmbeddingsClient(settings)
    llm = ClaudeClient(settings)

    chunks_to_upsert = []
    files_with_chunks: set[str] = set()
    files_with_chunks_rel: set[str] = set()
    current_paths: set[str] = set()
    repo_name = os.path.basename(repo_path)
    existing_files = cache.get_repo_files(repo_name)

    files = list(iter_files(repo_path, settings))
    total_files = len(files)
    if progress_cb:
        progress_cb(0, total_files, "chunking")

    ingest_ts = datetime.now(timezone.utc).isoformat()

    for index, file_path in enumerate(files, start=1):
        if settings.max_file_size_bytes > 0:
            try:
                if os.path.getsize(file_path) > settings.max_file_size_bytes:
                    if progress_cb:
                        progress_cb(index, total_files, "chunking")
                    continue
            except OSError:
                if progress_cb:
                    progress_cb(index, total_files, "chunking")
                continue

        rel_path = os.path.relpath(file_path, repo_path)
        rel_path = rel_path.replace(os.sep, "/")
        current_paths.add(rel_path)
        dir_path = os.path.dirname(rel_path)
        file_name = os.path.basename(rel_path)
        ext = os.path.splitext(rel_path)[1].lower()
        try:
            with open(file_path, "rb") as f:
                sample = f.read(4096)
            if not settings.index_binary_files and _looks_binary(sample):
                if progress_cb:
                    progress_cb(index, total_files, "chunking")
                continue
        except OSError:
            if progress_cb:
                progress_cb(index, total_files, "chunking")
            continue

        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            content = f.read()
        file_hash = sha256_text(content)
        cached_file_hash = existing_files.get(rel_path)
        should_force = settings.force_reindex or bool(force_reindex)
        if not should_force and cached_file_hash == file_hash:
            if progress_cb:
                progress_cb(index, total_files, "chunking")
            continue

        deps = _extract_dependencies(
            content, rel_path, repo_path, ext, current_paths
        )
        cache.set_file_deps(repo_name, rel_path, deps)

        if settings.summary_enabled:
            _ensure_file_summary(
                cache, llm, settings, file_path, content, rel_path
            )

        chunks = chunk_file(content, file_path, settings)
        chunk_count = len(chunks)
        for chunk_index, chunk in enumerate(chunks):
            content_hash = sha256_text(chunk.content)
            chunk_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{chunk.path}:{content_hash}"))
            cached_hash = cache.get_chunk_hash(chunk_id)
            if not should_force and cached_hash == content_hash:
                continue

            chunks_to_upsert.append(
                {
                    "id": chunk_id,
                    "content": chunk.content,
                    "path": chunk.path,
                    "path_rel": rel_path,
                    "dir": dir_path,
                    "file": file_name,
                    "ext": ext,
                    "chunk_index": chunk_index,
                    "chunk_count": chunk_count,
                    "lang": chunk.lang,
                    "symbol": chunk.symbol,
                    "repo": repo_name,
                    "content_hash": content_hash,
                    "updated_at": ingest_ts,
                }
            )
            files_with_chunks.add(chunk.path)
            files_with_chunks_rel.add(rel_path)
        cache.set_repo_file(repo_name, rel_path, file_hash)
        if progress_cb:
            progress_cb(index, total_files, "chunking")

    missing_paths = sorted(set(existing_files.keys()) - current_paths)
    if not chunks_to_upsert and not missing_paths:
        return -1

    vectors_to_upsert = embeddings.embed_texts(
        [c["content"] for c in chunks_to_upsert]
    )

    if progress_cb:
        progress_cb(total_files, total_files, "upsert")

    ensure_collection(settings, vector_size=len(vectors_to_upsert[0]))
    client = get_qdrant_client(settings)

    for rel_path in files_with_chunks_rel:
        client.delete(
            collection_name=settings.qdrant_collection,
            points_selector=qmodels.FilterSelector(
                filter=qmodels.Filter(
                    must=[
                        qmodels.FieldCondition(
                            key="repo",
                            match=qmodels.MatchValue(value=repo_name),
                        ),
                        qmodels.FieldCondition(
                            key="path_rel",
                            match=qmodels.MatchValue(value=rel_path),
                        ),
                    ]
                )
            ),
        )

    if missing_paths:
        for rel_path in missing_paths:
            client.delete(
                collection_name=settings.qdrant_collection,
                points_selector=qmodels.FilterSelector(
                    filter=qmodels.Filter(
                        must=[
                            qmodels.FieldCondition(
                                key="repo",
                                match=qmodels.MatchValue(value=repo_name),
                            ),
                            qmodels.FieldCondition(
                                key="path_rel",
                                match=qmodels.MatchValue(value=rel_path),
                            ),
                        ]
                    )
                ),
            )
        cache.delete_repo_files(repo_name, missing_paths)

    if chunks_to_upsert:
        batch_size = max(1, settings.upsert_batch_size)
        for start in range(0, len(chunks_to_upsert), batch_size):
            end = min(start + batch_size, len(chunks_to_upsert))
            client.upsert(
                collection_name=settings.qdrant_collection,
                points=[
                    qmodels.PointStruct(
                        id=chunks_to_upsert[i]["id"],
                        vector=vectors_to_upsert[i],
                        payload=chunks_to_upsert[i],
                    )
                    for i in range(start, end)
                ],
            )

    for c in chunks_to_upsert:
        cache.set_chunk_hash(c["id"], c["content_hash"])

    return len(chunks_to_upsert)


PY_IMPORT_RE = re.compile(r"^\s*import\s+([A-Za-z0-9_\.]+)")
PY_FROM_IMPORT_RE = re.compile(r"^\s*from\s+([A-Za-z0-9_\.]+)\s+import\s+")
JS_IMPORT_RE = re.compile(r"""^\s*import\s+.*?from\s+['"](.+?)['"]""")
JS_REQUIRE_RE = re.compile(r"""^\s*const\s+.*?=\s*require\(['"](.+?)['"]\)""")


def _extract_dependencies(
    content: str,
    rel_path: str,
    repo_path: str,
    ext: str,
    current_paths: set[str],
) -> list[str]:
    deps: list[str] = []
    if ext == ".py":
        for line in content.splitlines():
            match = PY_IMPORT_RE.match(line) or PY_FROM_IMPORT_RE.match(line)
            if not match:
                continue
            module = match.group(1)
            dep = _resolve_python_module(module, repo_path, current_paths)
            if dep and dep not in deps:
                deps.append(dep)
    elif ext in {".js", ".jsx", ".ts", ".tsx"}:
        base_dir = os.path.dirname(rel_path)
        for line in content.splitlines():
            match = JS_IMPORT_RE.match(line) or JS_REQUIRE_RE.match(line)
            if not match:
                continue
            target = match.group(1)
            dep = _resolve_js_module(target, base_dir, repo_path, current_paths)
            if dep and dep not in deps:
                deps.append(dep)
    return deps


def _resolve_python_module(
    module: str, repo_path: str, current_paths: set[str]
) -> str | None:
    rel = module.replace(".", "/")
    candidates = [f"{rel}.py", f"{rel}/__init__.py"]
    for cand in candidates:
        if cand in current_paths:
            return cand
        if os.path.isfile(os.path.join(repo_path, cand)):
            return cand
    return None


def _resolve_js_module(
    target: str, base_dir: str, repo_path: str, current_paths: set[str]
) -> str | None:
    if not target.startswith("."):
        return None
    rel = os.path.normpath(os.path.join(base_dir, target)).replace("\\", "/")
    candidates = [
        rel,
        f"{rel}.ts",
        f"{rel}.tsx",
        f"{rel}.js",
        f"{rel}.jsx",
        f"{rel}/index.ts",
        f"{rel}/index.tsx",
        f"{rel}/index.js",
        f"{rel}/index.jsx",
    ]
    for cand in candidates:
        if cand in current_paths:
            return cand
        if os.path.isfile(os.path.join(repo_path, cand)):
            return cand
    return None


def _looks_binary(sample: bytes) -> bool:
    if not sample:
        return False
    if b"\x00" in sample:
        return True
    text_chars = bytearray({7, 8, 9, 10, 12, 13, 27} | set(range(0x20, 0x7F)))
    nontext = sum(byte not in text_chars for byte in sample)
    return (nontext / len(sample)) > 0.3
def _ensure_file_summary(
    cache: SQLiteCache,
    llm: ClaudeClient,
    settings: Settings,
    file_path: str,
    content: str,
    rel_path: str,
) -> None:
    if not settings.summary_enabled:
        return
    if len(content.split()) < settings.summary_min_tokens:
        return
    content_hash = sha256_text(content)
    cached = cache.get_file_summary(rel_path)
    if cached and cached[0] == content_hash:
        return
    prompt = (
        "Resume el siguiente archivo de codigo para busqueda. "
        "Incluye: proposito, funciones/clases clave, dependencias importantes. "
        "Maximo 8 viñetas.\n\n"
        f"Archivo: {rel_path}\n\n"
        f"Contenido:\n{content}\n"
    )
    summary = llm.ask(prompt)
    cache.set_file_summary(rel_path, content_hash, summary)

