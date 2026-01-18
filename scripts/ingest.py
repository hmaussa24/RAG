from __future__ import annotations

import argparse
import os

from app.config import get_settings
from app.git_sync import sync_repo
from app.ingest import ingest_repo
from app.retrieval import BM25Index, load_all_chunks


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", required=True, help="URL o path local del repo")
    args = parser.parse_args()

    settings = get_settings()
    os.makedirs(settings.data_dir, exist_ok=True)
    os.makedirs(settings.repos_dir, exist_ok=True)

    repo_path = sync_repo(args.repo, settings.repos_dir)
    upserted = ingest_repo(repo_path, settings)

    bm25 = BM25Index(settings)
    docs = load_all_chunks(settings)
    bm25.build(
        [
            {"id": d["id"], "content": d["content"], "metadata": d["metadata"]}
            for d in docs
        ]
    )

    print(f"Chunks indexados: {upserted}")


if __name__ == "__main__":
    main()

