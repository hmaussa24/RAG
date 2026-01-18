from __future__ import annotations

import os
import json
import sqlite3
from contextlib import contextmanager


class SQLiteCache:
    def __init__(self, db_path: str) -> None:
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        self.db_path = db_path
        self._init_db()

    @contextmanager
    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        try:
            yield conn
        finally:
            conn.close()

    def _init_db(self) -> None:
        with self._conn() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS response_cache (
                    cache_key TEXT PRIMARY KEY,
                    response TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS chunk_hashes (
                    chunk_id TEXT PRIMARY KEY,
                    content_hash TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    job_id TEXT PRIMARY KEY,
                    payload TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS chat_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    repo TEXT NOT NULL,
                    payload TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS retrieval_metrics (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    payload TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS file_summaries (
                    file_path TEXT PRIMARY KEY,
                    content_hash TEXT NOT NULL,
                    summary TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS repo_files (
                    repo TEXT NOT NULL,
                    path_rel TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    PRIMARY KEY (repo, path_rel)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS file_deps (
                    repo TEXT NOT NULL,
                    path_rel TEXT NOT NULL,
                    deps TEXT NOT NULL,
                    PRIMARY KEY (repo, path_rel)
                )
                """
            )
            conn.commit()

    def get_response(self, cache_key: str) -> str | None:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT response FROM response_cache WHERE cache_key = ?",
                (cache_key,),
            ).fetchone()
            return row[0] if row else None

    def set_response(self, cache_key: str, response: str) -> None:
        with self._conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO response_cache (cache_key, response) VALUES (?, ?)",
                (cache_key, response),
            )
            conn.commit()

    def get_chunk_hash(self, chunk_id: str) -> str | None:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT content_hash FROM chunk_hashes WHERE chunk_id = ?",
                (chunk_id,),
            ).fetchone()
            return row[0] if row else None

    def set_chunk_hash(self, chunk_id: str, content_hash: str) -> None:
        with self._conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO chunk_hashes (chunk_id, content_hash) VALUES (?, ?)",
                (chunk_id, content_hash),
            )
            conn.commit()

    def set_job(self, job_id: str, payload: dict) -> None:
        with self._conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO jobs (job_id, payload) VALUES (?, ?)",
                (job_id, json.dumps(payload)),
            )
            conn.commit()

    def get_job(self, job_id: str) -> dict | None:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT payload FROM jobs WHERE job_id = ?",
                (job_id,),
            ).fetchone()
            if not row:
                return None
            return json.loads(row[0])

    def list_jobs(self, limit: int = 50) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT payload FROM jobs ORDER BY rowid DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [json.loads(row[0]) for row in rows]

    def add_chat_entry(self, repo: str, payload: dict) -> None:
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO chat_history (repo, payload) VALUES (?, ?)",
                (repo, json.dumps(payload)),
            )
            conn.commit()

    def list_chat_history(self, repo: str, limit: int = 50) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT payload FROM chat_history WHERE repo = ? ORDER BY id DESC LIMIT ?",
                (repo, limit),
            ).fetchall()
            return [json.loads(row[0]) for row in rows]

    def add_retrieval_metric(self, payload: dict) -> None:
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO retrieval_metrics (payload) VALUES (?)",
                (json.dumps(payload),),
            )
            conn.commit()

    def list_retrieval_metrics(self, limit: int = 200) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT payload FROM retrieval_metrics ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [json.loads(row[0]) for row in rows]

    def get_file_summary(self, file_path: str) -> tuple[str, str] | None:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT content_hash, summary FROM file_summaries WHERE file_path = ?",
                (file_path,),
            ).fetchone()
            if not row:
                return None
            return row[0], row[1]

    def set_file_summary(self, file_path: str, content_hash: str, summary: str) -> None:
        with self._conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO file_summaries (file_path, content_hash, summary) VALUES (?, ?, ?)",
                (file_path, content_hash, summary),
            )
            conn.commit()

    def get_repo_files(self, repo: str) -> dict[str, str]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT path_rel, content_hash FROM repo_files WHERE repo = ?",
                (repo,),
            ).fetchall()
            return {row[0]: row[1] for row in rows}

    def set_repo_file(self, repo: str, path_rel: str, content_hash: str) -> None:
        with self._conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO repo_files (repo, path_rel, content_hash) VALUES (?, ?, ?)",
                (repo, path_rel, content_hash),
            )
            conn.commit()

    def delete_repo_files(self, repo: str, paths: list[str]) -> None:
        if not paths:
            return
        with self._conn() as conn:
            conn.executemany(
                "DELETE FROM repo_files WHERE repo = ? AND path_rel = ?",
                [(repo, path) for path in paths],
            )
            conn.commit()

    def set_file_deps(self, repo: str, path_rel: str, deps: list[str]) -> None:
        with self._conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO file_deps (repo, path_rel, deps) VALUES (?, ?, ?)",
                (repo, path_rel, json.dumps(deps)),
            )
            conn.commit()

    def get_file_deps(self, repo: str, path_rel: str) -> list[str]:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT deps FROM file_deps WHERE repo = ? AND path_rel = ?",
                (repo, path_rel),
            ).fetchone()
            if not row:
                return []
            try:
                return json.loads(row[0])
            except json.JSONDecodeError:
                return []

