from __future__ import annotations

import os
from pathlib import Path

from git import Repo


def _repo_name_from_url(repo_url: str) -> str:
    name = repo_url.rstrip("/").split("/")[-1]
    if name.endswith(".git"):
        name = name[:-4]
    return name


def sync_repo(repo_url_or_path: str, repos_dir: str) -> str:
    os.makedirs(repos_dir, exist_ok=True)
    expanded_path = os.path.abspath(os.path.expanduser(repo_url_or_path))
    if os.path.isdir(expanded_path):
        return expanded_path

    if _looks_like_local_path(repo_url_or_path):
        raise ValueError(f"Ruta local no encontrada: {expanded_path}")

    repo_name = _repo_name_from_url(repo_url_or_path)
    repo_path = Path(repos_dir) / repo_name

    if repo_path.exists():
        repo = Repo(str(repo_path))
        repo.remotes.origin.pull()
    else:
        Repo.clone_from(repo_url_or_path, str(repo_path))

    return str(repo_path)


def _looks_like_local_path(value: str) -> bool:
    return value.startswith((".", "/", "~")) or os.path.sep in value

