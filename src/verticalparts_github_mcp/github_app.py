from __future__ import annotations

import time
from dataclasses import dataclass

import httpx
import jwt

from .config import settings

_JWT_TTL_SECONDS = 9 * 60  # GitHub aceita no máximo 10 minutos; margem de segurança
_TOKEN_REFRESH_MARGIN_SECONDS = 5 * 60


@dataclass
class _CachedToken:
    token: str
    expires_at: float


class GitHubAppAuth:
    """Autenticação por GitHub App: assina um JWT com a chave privada do App,
    troca por um installation access token de curta duração (~1h) e cacheia
    em memória até perto de expirar."""

    def __init__(self) -> None:
        self._cached: _CachedToken | None = None

    def _build_jwt(self) -> str:
        settings.validate_runtime()
        now = int(time.time())
        payload = {
            "iat": now - 30,
            "exp": now + _JWT_TTL_SECONDS,
            "iss": settings.github_app_id,
        }
        private_key = settings.github_app_private_key_path.read_text(encoding="utf-8")
        return jwt.encode(payload, private_key, algorithm="RS256")

    async def get_installation_token(self, *, force_refresh: bool = False) -> str:
        if not force_refresh and self._cached and self._cached.expires_at - time.time() > _TOKEN_REFRESH_MARGIN_SECONDS:
            return self._cached.token

        app_jwt = self._build_jwt()
        url = f"{settings.github_api_base}/app/installations/{settings.github_app_installation_id}/access_tokens"
        headers = {
            "Authorization": f"Bearer {app_jwt}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(url, headers=headers)
        if resp.status_code != 201:
            raise RuntimeError(
                f"Falha ao obter installation token ({resp.status_code}): {resp.text[:500]}"
            )
        data = resp.json()
        # formato: "2026-09-19T18:00:00Z"
        expires_at = time.mktime(time.strptime(data["expires_at"], "%Y-%m-%dT%H:%M:%SZ")) - time.timezone
        self._cached = _CachedToken(token=data["token"], expires_at=expires_at)
        return self._cached.token


github_app_auth = GitHubAppAuth()
