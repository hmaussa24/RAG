from dataclasses import dataclass
import os

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    qdrant_url: str
    qdrant_collection: str
    data_dir: str
    repos_dir: str
    bm25_index_path: str
    local_repos_root: str
    embeddings_provider: str
    embeddings_model: str
    claude_model: str
    anthropic_api_key: str | None
    chunk_min_tokens: int
    chunk_max_tokens: int
    chunk_overlap_tokens: int
    bm25_top_k: int
    vector_top_k: int
    rerank_top_k: int
    max_context_chunks: int
    boosted_dirs: list[str]
    reranker_enabled: bool
    reranker_model: str | None
    max_chunks_per_file: int
    symbol_expansion_enabled: bool
    symbol_expansion_limit: int
    strict_mode_enabled: bool
    min_context_chunks: int
    dynamic_topk_enabled: bool
    short_query_tokens: int
    short_query_bm25_top_k: int
    short_query_vector_top_k: int
    short_query_rerank_top_k: int
    long_query_bm25_top_k: int
    long_query_vector_top_k: int
    long_query_rerank_top_k: int
    summary_enabled: bool
    summary_min_tokens: int
    summary_model: str | None
    prompt_compression_enabled: bool
    prompt_compression_max_chars: int
    sanitize_prompt_enabled: bool
    allowed_origins: list[str]
    rate_limit_enabled: bool
    rate_limit_max_requests: int
    rate_limit_window_seconds: int
    scheduled_reindex_enabled: bool
    scheduled_reindex_interval_sec: int
    dep_graph_enabled: bool
    dep_graph_max_files: int
    dep_graph_max_chunks: int
    index_all_files: bool
    force_reindex: bool
    upsert_batch_size: int
    max_file_size_bytes: int
    index_binary_files: bool


def get_settings() -> Settings:
    load_dotenv()
    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    data_dir = os.getenv("DATA_DIR", os.path.join(project_root, "data"))
    repos_dir = os.getenv("REPOS_DIR", os.path.join(data_dir, "repos"))
    bm25_index_path = os.getenv(
        "BM25_INDEX_PATH", os.path.join(data_dir, "bm25_index.pkl")
    )
    local_repos_root = os.path.expanduser(
        os.getenv("LOCAL_REPOS_ROOT", os.path.join(project_root, "repos_locales"))
    )

    return Settings(
        qdrant_url=os.getenv("QDRANT_URL", "http://localhost:6333"),
        qdrant_collection=os.getenv("QDRANT_COLLECTION", "code_chunks"),
        data_dir=data_dir,
        repos_dir=repos_dir,
        bm25_index_path=bm25_index_path,
        local_repos_root=local_repos_root,
        embeddings_provider=os.getenv("EMBEDDINGS_PROVIDER", "sentence_transformers"),
        embeddings_model=os.getenv("EMBEDDINGS_MODEL", "all-MiniLM-L6-v2"),
        claude_model=os.getenv("CLAUDE_MODEL", "claude-sonnet-4-5-20250929"),
        anthropic_api_key=os.getenv("ANTHROPIC_API_KEY"),
        chunk_min_tokens=int(os.getenv("CHUNK_MIN_TOKENS", "80")),
        chunk_max_tokens=int(os.getenv("CHUNK_MAX_TOKENS", "600")),
        chunk_overlap_tokens=int(os.getenv("CHUNK_OVERLAP_TOKENS", "40")),
        bm25_top_k=int(os.getenv("BM25_TOP_K", "20")),
        vector_top_k=int(os.getenv("VECTOR_TOP_K", "20")),
        rerank_top_k=int(os.getenv("RERANK_TOP_K", "8")),
        max_context_chunks=int(os.getenv("MAX_CONTEXT_CHUNKS", "5")),
        boosted_dirs=[
            d.strip()
            for d in os.getenv("BOOSTED_DIRS", "src,app,lib").split(",")
            if d.strip()
        ],
        reranker_enabled=os.getenv("RERANKER_ENABLED", "false").lower() == "true",
        reranker_model=os.getenv("RERANKER_MODEL"),
        max_chunks_per_file=int(os.getenv("MAX_CHUNKS_PER_FILE", "2")),
        symbol_expansion_enabled=os.getenv("SYMBOL_EXPANSION_ENABLED", "true").lower()
        == "true",
        symbol_expansion_limit=int(os.getenv("SYMBOL_EXPANSION_LIMIT", "8")),
        strict_mode_enabled=os.getenv("STRICT_MODE_ENABLED", "true").lower()
        == "true",
        min_context_chunks=int(os.getenv("MIN_CONTEXT_CHUNKS", "1")),
        dynamic_topk_enabled=os.getenv("DYNAMIC_TOPK_ENABLED", "true").lower()
        == "true",
        short_query_tokens=int(os.getenv("SHORT_QUERY_TOKENS", "6")),
        short_query_bm25_top_k=int(os.getenv("SHORT_QUERY_BM25_TOP_K", "12")),
        short_query_vector_top_k=int(
            os.getenv("SHORT_QUERY_VECTOR_TOP_K", "12")
        ),
        short_query_rerank_top_k=int(os.getenv("SHORT_QUERY_RERANK_TOP_K", "6")),
        long_query_bm25_top_k=int(os.getenv("LONG_QUERY_BM25_TOP_K", "24")),
        long_query_vector_top_k=int(os.getenv("LONG_QUERY_VECTOR_TOP_K", "24")),
        long_query_rerank_top_k=int(os.getenv("LONG_QUERY_RERANK_TOP_K", "8")),
        summary_enabled=os.getenv("SUMMARY_ENABLED", "false").lower() == "true",
        summary_min_tokens=int(os.getenv("SUMMARY_MIN_TOKENS", "1200")),
        summary_model=os.getenv("SUMMARY_MODEL"),
        prompt_compression_enabled=os.getenv("PROMPT_COMPRESSION_ENABLED", "true").lower()
        == "true",
        prompt_compression_max_chars=int(
            os.getenv("PROMPT_COMPRESSION_MAX_CHARS", "12000")
        ),
        sanitize_prompt_enabled=os.getenv("SANITIZE_PROMPT_ENABLED", "true").lower()
        == "true",
        allowed_origins=[
            origin.strip()
            for origin in os.getenv(
                "ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
            ).split(",")
            if origin.strip()
        ],
        rate_limit_enabled=os.getenv("RATE_LIMIT_ENABLED", "false").lower()
        == "true",
        rate_limit_max_requests=int(os.getenv("RATE_LIMIT_MAX_REQUESTS", "60")),
        rate_limit_window_seconds=int(
            os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60")
        ),
        scheduled_reindex_enabled=os.getenv("SCHEDULED_REINDEX_ENABLED", "false").lower()
        == "true",
        scheduled_reindex_interval_sec=int(
            os.getenv("SCHEDULED_REINDEX_INTERVAL_SEC", "3600")
        ),
        dep_graph_enabled=os.getenv("DEP_GRAPH_ENABLED", "true").lower() == "true",
        dep_graph_max_files=int(os.getenv("DEP_GRAPH_MAX_FILES", "6")),
        dep_graph_max_chunks=int(os.getenv("DEP_GRAPH_MAX_CHUNKS", "6")),
        index_all_files=os.getenv("INDEX_ALL_FILES", "false").lower() == "true",
        force_reindex=os.getenv("FORCE_REINDEX", "false").lower() == "true",
        upsert_batch_size=int(os.getenv("UPSERT_BATCH_SIZE", "64")),
        max_file_size_bytes=int(os.getenv("MAX_FILE_SIZE_BYTES", "2000000")),
        index_binary_files=os.getenv("INDEX_BINARY_FILES", "false").lower()
        == "true",
    )

