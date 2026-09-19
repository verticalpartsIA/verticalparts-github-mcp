from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()


def _bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    mcp_transport: str = os.getenv("MCP_TRANSPORT", "stdio")
    mcp_host: str = os.getenv("MCP_HOST", "127.0.0.1")
    mcp_port: int = int(os.getenv("MCP_PORT", "8021"))

    github_app_id: str = os.getenv("GITHUB_APP_ID", "")
    github_app_private_key_path: Path = Path(
        os.getenv("GITHUB_APP_PRIVATE_KEY_PATH", "./secrets/github-app-private-key.pem")
    ).expanduser()
    github_app_installation_id: str = os.getenv("GITHUB_APP_INSTALLATION_ID", "")
    github_api_base: str = os.getenv("GITHUB_API_BASE", "https://api.github.com").rstrip("/")
    github_default_org: str = os.getenv("GITHUB_DEFAULT_ORG", "verticalpartsIA")

    repos_file: Path = Path(os.getenv("GITHUB_REPOS_FILE", "./config/repos.yaml"))
    policies_file: Path = Path(os.getenv("GITHUB_POLICIES_FILE", "./config/policies.yaml"))
    audit_log: Path = Path(os.getenv("GITHUB_AUDIT_LOG", "./data/audit.jsonl"))

    allow_break_glass: bool = _bool("GITHUB_ALLOW_BREAK_GLASS", False)

    def validate_runtime(self) -> None:
        if not self.github_app_id:
            raise RuntimeError("GITHUB_APP_ID não configurado")
        if not self.github_app_installation_id:
            raise RuntimeError("GITHUB_APP_INSTALLATION_ID não configurado")
        if not self.github_app_private_key_path.exists():
            raise RuntimeError(f"Chave privada do GitHub App não encontrada: {self.github_app_private_key_path}")


settings = Settings()
