from __future__ import annotations

from pathlib import Path
from typing import Any
import yaml

from .config import settings


def load_repos() -> dict[str, Any]:
    path: Path = settings.repos_file
    if not path.exists():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return data.get("repos", {})


def get_repo_policy(name: str) -> dict[str, Any]:
    return load_repos().get(name, {})
