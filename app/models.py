from pydantic import BaseModel, Field


class RetrievalFilters(BaseModel):
    repo: str | None = None
    path_prefix: str | None = None
    lang: str | None = None


class AskRequest(BaseModel):
    question: str = Field(min_length=3)
    filters: RetrievalFilters | None = None


class AskResponse(BaseModel):
    answer: str
    sources: list[dict]
    confidence: float | None = None
    used_chunks: int | None = None


class IngestRequest(BaseModel):
    repo: str = Field(min_length=3)
    force: bool = False


class IngestResponse(BaseModel):
    job_id: str
    status: str


class ReposResponse(BaseModel):
    repos: list[str]


class RepoDetailItem(BaseModel):
    name: str
    chunks: int
    langs: dict[str, int]
    last_indexed: str | None = None


class ReposDetailsResponse(BaseModel):
    items: list[RepoDetailItem]


class ReindexResponse(BaseModel):
    total_chunks: int


class StatsResponse(BaseModel):
    total_chunks: int
    repos: dict[str, int]
    langs: dict[str, int]


class ChunkItem(BaseModel):
    id: str
    repo: str | None = None
    path: str | None = None
    lang: str | None = None
    symbol: str | None = None
    preview: str | None = None


class ChunksResponse(BaseModel):
    items: list[ChunkItem]
    next_offset: str | None = None


class ChunkDetailResponse(BaseModel):
    id: str
    repo: str | None = None
    path: str | None = None
    lang: str | None = None
    symbol: str | None = None
    content: str | None = None


class LocalReposResponse(BaseModel):
    root: str
    repos: list[str]


class IngestLocalRequest(BaseModel):
    name: str = Field(min_length=1)
    force: bool = False


class IngestLocalResponse(BaseModel):
    job_id: str
    status: str


class JobStatusResponse(BaseModel):
    id: str
    status: str
    stage: str | None = None
    repo_path: str | None = None
    processed_files: int = 0
    total_files: int = 0
    chunks_indexados: int = 0
    error: str | None = None
    started_at: str | None = None
    finished_at: str | None = None


class JobErrorItem(BaseModel):
    ts: str
    job_id: str
    repo_path: str
    error: str


class JobsErrorsResponse(BaseModel):
    items: list[JobErrorItem]


class JobsListResponse(BaseModel):
    items: list[JobStatusResponse]


class ChatHistoryItem(BaseModel):
    at: str
    question: str
    answer: str
    filters: RetrievalFilters | None = None
    sources: list[dict]


class ChatHistoryResponse(BaseModel):
    items: list[ChatHistoryItem]


class RetrievalMetricItem(BaseModel):
    ts: str
    question: str
    query_tokens: int
    repo: str | None = None
    bm25_top_k: int
    vector_top_k: int
    rerank_top_k: int
    bm25_hits: int
    vector_hits: int
    final_hits: int
    cache_hit: bool


class RetrievalMetricsResponse(BaseModel):
    items: list[RetrievalMetricItem]


class DebugRetrieveResponse(BaseModel):
    hits_count: int
    used_filters: dict | None = None
    sources: list[dict]
    context_chunks: list[str]

