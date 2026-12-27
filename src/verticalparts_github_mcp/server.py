from __future__ import annotations

import json
import re
from typing import Any

from mcp.server.fastmcp import FastMCP

from .audit import write_audit
from .config import settings
from .github_client import github
from .registry import load_repos
from .safety import Risk, require_confirmation

mcp = FastMCP("VerticalParts GitHub", host=settings.mcp_host, port=settings.mcp_port)


# --------------------------------------------------------------------------
# Validadores
# --------------------------------------------------------------------------

def _org(org: str | None) -> str:
    value = (org or settings.github_default_org).strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}", value):
        raise ValueError("Nome de organização inválido")
    return value


def _repo(repo: str) -> str:
    value = (repo or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,100}", value):
        raise ValueError("Nome de repositório inválido")
    return value


def _branch(branch: str) -> str:
    value = (branch or "").strip()
    if not value or value.startswith("-") or ".." in value or value.endswith(".lock"):
        raise ValueError("Nome de branch inválido")
    return value


def _username(username: str) -> str:
    value = (username or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?", value):
        raise ValueError("Username GitHub inválido")
    return value


def _path(path: str) -> str:
    value = (path or "").strip()
    if not value or value.startswith("/") or ".." in value.split("/"):
        raise ValueError("Path deve ser relativo ao repositório, sem path traversal")
    lowered = value.lower()
    base = value.rsplit("/", 1)[-1].lower()
    secret_names = {".env", "id_rsa", "id_ed25519", "credentials.json", "service-account.json"}
    if base in secret_names or base.startswith(".env.") or lowered.endswith((".pem", ".key", ".p12", ".pfx")):
        raise PermissionError("Leitura/escrita de arquivo potencialmente secreto bloqueada por esta tool")
    return value


def _secret_name(name: str) -> str:
    value = (name or "").strip()
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value):
        raise ValueError("Nome de secret/variável inválido (use letras, números e underscore)")
    return value


def _json_arg(value: str | dict[str, Any] | list[Any] | None) -> Any:
    if isinstance(value, str):
        return json.loads(value) if value else None
    return value


# --------------------------------------------------------------------------
# Contexto / whoami
# --------------------------------------------------------------------------

@mcp.tool()
async def gh_whoami() -> Any:
    """Identifica o GitHub App autenticado e lista os repositórios que a instalação enxerga."""
    app = await github.get_app()
    repos = await github.get_installation_repositories()
    return {"app": {"id": app.get("id"), "name": app.get("name"), "slug": app.get("slug")}, "repositories": repos}


@mcp.tool()
async def gh_list_registered_repos() -> dict[str, Any]:
    """Lista os repositórios registrados em config/repos.yaml do runtime, com criticidade/contexto."""
    return load_repos()


# --------------------------------------------------------------------------
# Repositórios
# --------------------------------------------------------------------------

@mcp.tool()
async def gh_list_repos(org: str | None = None, page: int = 1, per_page: int = 30) -> Any:
    """Lista repositórios de uma organização (padrão: verticalpartsIA)."""
    o = _org(org)
    p = max(1, int(page))
    limit = max(1, min(int(per_page), 100))
    return await github.list_org_repos(o, p, limit)


@mcp.tool()
async def gh_get_repo(repo: str, org: str | None = None) -> Any:
    """Consulta detalhes de um repositório."""
    return await github.get_repo(_org(org), _repo(repo))


@mcp.tool()
async def gh_create_repo(
    name: str, description: str = "", private: bool = True, org: str | None = None, confirmation: str | None = None
) -> Any:
    """Cria um repositório novo na organização. Exige confirmation='CONFIRMO'."""
    require_confirmation(Risk.CRITICAL, confirmation)
    o = _org(org)
    n = _repo(name)
    result = await github.create_repo(o, n, private, description)
    write_audit("gh_create_repo", {"org": o, "repo": n, "private": private, "ok": True})
    return result


@mcp.tool()
async def gh_archive_repo(repo: str, archived: bool = True, org: str | None = None, confirmation: str | None = None) -> Any:
    """Arquiva (ou desarquiva com archived=False) um repositório. Reversível. Exige confirmation='CONFIRMO'."""
    require_confirmation(Risk.CRITICAL, confirmation)
    o, r = _org(org), _repo(repo)
    result = await github.archive_repo(o, r, archived)
    write_audit("gh_archive_repo", {"org": o, "repo": r, "archived": archived, "ok": True})
    return result


@mcp.tool()
async def gh_delete_repo(repo: str, org: str | None = None, confirmation: str | None = None) -> Any:
    """Apaga um repositório PERMANENTEMENTE. Não é o mesmo que arquivar. Exige confirmation='CONFIRMO_DESTRUTIVO'."""
    require_confirmation(Risk.DESTRUCTIVE, confirmation)
    o, r = _org(org), _repo(repo)
    result = await github.delete_repo(o, r)
    write_audit("gh_delete_repo", {"org": o, "repo": r, "ok": True})
    return result


@mcp.tool()
async def gh_list_branches(repo: str, org: str | None = None) -> Any:
    """Lista branches de um repositório."""
    return await github.list_branches(_org(org), _repo(repo))


@mcp.tool()
async def gh_create_branch(repo: str, branch: str, from_ref: str = "main", org: str | None = None, confirmation: str | None = None) -> Any:
    """Cria uma branch nova a partir de outra referência. Exige confirmation='CONFIRMO'."""
    require_confirmation(Risk.CRITICAL, confirmation)
    o, r = _org(org), _repo(repo)
    b, f = _branch(branch), _branch(from_ref)
    result = await github.create_branch(o, r, b, f)
    write_audit("gh_create_branch", {"org": o, "repo": r, "branch": b, "from_ref": f, "ok": True})
    return result


@mcp.tool()
async def gh_delete_branch(repo: str, branch: str, org: str | None = None, confirmation: str | None = None) -> Any:
    """Apaga uma branch. Exige confirmation='CONFIRMO_DESTRUTIVO'. Recusa apagar main/master."""
    b = _branch(branch)
    if b in {"main", "master"}:
        raise PermissionError("Remoção da branch padrão bloqueada por esta tool; use gh_delete_repo se a intenção é outra")
    require_confirmation(Risk.DESTRUCTIVE, confirmation)
    o, r = _org(org), _repo(repo)
    result = await github.delete_branch(o, r, b)
    write_audit("gh_delete_branch", {"org": o, "repo": r, "branch": b, "ok": True})
    return result


@mcp.tool()
async def gh_set_branch_protection(repo: str, branch: str, rules_json: str, org: str | None = None, confirmation: str | None = None) -> Any:
    """Define regras de proteção de branch (JSON no formato da API GitHub 'Update branch protection'). Exige confirmation='CONFIRMO'."""
    require_confirmation(Risk.CRITICAL, confirmation)
    o, r, b = _org(org), _repo(repo), _branch(branch)
    rules = json.loads(rules_json)
    result = await github.set_branch_protection(o, r, b, rules)
    write_audit("gh_set_branch_protection", {"org": o, "repo": r, "branch": b, "ok": True})
    return result


# --------------------------------------------------------------------------
# Arquivos
# --------------------------------------------------------------------------

@mcp.tool()
async def gh_get_file_contents(repo: str, path: str, ref: str | None = None, org: str | None = None) -> Any:
    """Lê o conteúdo de um arquivo do repositório. Bloqueia nomes de arquivo tipicamente secretos."""
    o, r, p = _org(org), _repo(repo), _path(path)
    return await github.get_file_contents(o, r, p, ref)


@mcp.tool()
async def gh_commit_file(
    repo: str,
    path: str,
    content: str,
    message: str,
    branch: str,
    sha: str | None = None,
    org: str | None = None,
    confirmation: str | None = None,
) -> Any:
    """Cria ou atualiza um arquivo (commit direto na branch). Para atualizar um arquivo existente, informe o `sha` atual (evita sobrescrita cega). Exige confirmation='CONFIRMO'."""
    require_confirmation(Risk.CRITICAL, confirmation)
    o, r, p, b = _org(org), _repo(repo), _path(path), _branch(branch)
    result = await github.commit_file(o, r, p, content, message, b, sha)
    write_audit("gh_commit_file", {"org": o, "repo": r, "path": p, "branch": b, "ok": True})
    return result


@mcp.tool()
async def gh_delete_file(repo: str, path: str, message: str, branch: str, sha: str, org: str | None = None, confirmation: str | None = None) -> Any:
    """Remove um arquivo do repositório (commit de remoção). Exige confirmation='CONFIRMO_DESTRUTIVO'."""
    require_confirmation(Risk.DESTRUCTIVE, confirmation)
    o, r, p, b = _org(org), _repo(repo), _path(path), _branch(branch)
    result = await github.delete_file(o, r, p, message, b, sha)
    write_audit("gh_delete_file", {"org": o, "repo": r, "path": p, "branch": b, "ok": True})
    return result


# --------------------------------------------------------------------------
# Issues
# --------------------------------------------------------------------------

@mcp.tool()
async def gh_list_issues(repo: str, state: str = "open", page: int = 1, per_page: int = 30, org: str | None = None) -> Any:
    """Lista issues (state: open|closed|all). Nota: a API do GitHub inclui pull requests nessa listagem."""
    if state not in {"open", "closed", "all"}:
        raise ValueError("state deve ser open, closed ou all")
    o, r = _org(org), _repo(repo)
    p, limit = max(1, int(page)), max(1, min(int(per_page), 100))
    return await github.list_issues(o, r, state, p, limit)


@mcp.tool()
async def gh_get_issue(repo: str, number: int, org: str | None = None) -> Any:
    """Consulta uma issue específica."""
    return await github.get_issue(_org(org), _repo(repo), int(number))


@mcp.tool()
async def gh_create_issue(repo: str, title: str, body: str = "", labels: list[str] | None = None, org: str | None = None, confirmation: str | None = None) -> Any:
    """Cria uma issue. Exige confirmation='CONFIRMO'."""
    require_confirmation(Risk.CRITICAL, confirmation)
    o, r = _org(org), _repo(repo)
    result = await github.create_issue(o, r, title, body, labels)
    write_audit("gh_create_issue", {"org": o, "repo": r, "title": title, "ok": True})
    return result


@mcp.tool()
async def gh_comment_issue(repo: str, number: int, body: str, org: str | None = None, confirmation: str | None = None) -> Any:
    """Comenta em uma issue ou PR (mesmo endpoint no GitHub). Exige confirmation='CONFIRMO'."""
    require_confirmation(Risk.CRITICAL, confirmation)
    o, r = _org(org), _repo(repo)
    result = await github.comment_issue(o, r, int(number), body)
    write_audit("gh_comment_issue", {"org": o, "repo": r, "number": number, "ok": True})
    return result


# --------------------------------------------------------------------------
# Discussions
# --------------------------------------------------------------------------

@mcp.tool()
async def gh_list_discussions(repo: str, page: int = 1, per_page: int = 30, org: str | None = None) -> Any:
    """Lista as discussions de um repositório."""
    p, limit = max(1, int(page)), max(1, min(int(per_page), 100))
    return await github.list_discussions(_org(org), _repo(repo), p, limit)


@mcp.tool()
async def gh_get_discussion(repo: str, number: int, org: str | None = None) -> Any:
    """Consulta uma discussion específica."""
    return await github.get_discussion(_org(org), _repo(repo), int(number))


@mcp.tool()
async def gh_list_discussion_comments(repo: str, number: int, page: int = 1, per_page: int = 30, org: str | None = None) -> Any:
    """Lista os comentários de uma discussion."""
    p, limit = max(1, int(page)), max(1, min(int(per_page), 100))
    return await github.list_discussion_comments(_org(org), _repo(repo), int(number), p, limit)


@mcp.tool()
async def gh_comment_discussion(repo: str, number: int, body: str, org: str | None = None, confirmation: str | None = None) -> Any:
    """Comenta em uma discussion. Exige confirmation='CONFIRMO'."""
    require_confirmation(Risk.CRITICAL, confirmation)
    o, r = _org(org), _repo(repo)
    result = await github.comment_discussion(o, r, int(number), body)
    write_audit("gh_comment_discussion", {"org": o, "repo": r, "number": number, "ok": True})
    return result


# --------------------------------------------------------------------------
# Pull requests
# --------------------------------------------------------------------------

@mcp.tool()
async def gh_list_pull_requests(repo: str, state: str = "open", page: int = 1, per_page: int = 30, org: str | None = None) -> Any:
    """Lista pull requests (state: open|closed|all)."""
    if state not in {"open", "closed", "all"}:
        raise ValueError("state deve ser open, closed ou all")
    o, r = _org(org), _repo(repo)
    p, limit = max(1, int(page)), max(1, min(int(per_page), 100))
    return await github.list_pull_requests(o, r, state, p, limit)


@mcp.tool()
async def gh_get_pull_request(repo: str, number: int, method: str = "get", org: str | None = None) -> Any:
    """Consulta um PR. method: get|files|commits|reviews."""
    if method not in {"get", "files", "commits", "reviews"}:
        raise ValueError("method deve ser get, files, commits ou reviews")
    return await github.get_pull_request(_org(org), _repo(repo), int(number), method)


@mcp.tool()
async def gh_create_pull_request(
    repo: str, title: str, head: str, base: str = "main", body: str = "", draft: bool = False, org: str | None = None, confirmation: str | None = None
) -> Any:
    """Cria um pull request. Exige confirmation='CONFIRMO'."""
    require_confirmation(Risk.CRITICAL, confirmation)
    o, r = _org(org), _repo(repo)
    result = await github.create_pull_request(o, r, title, head, base, body, draft)
    write_audit("gh_create_pull_request", {"org": o, "repo": r, "head": head, "base": base, "ok": True})
    return result


@mcp.tool()
async def gh_merge_pull_request(repo: str, number: int, merge_method: str = "merge", org: str | None = None, confirmation: str | None = None) -> Any:
    """Faz merge de um PR. merge_method: merge|squash|rebase. Exige confirmation='CONFIRMO'."""
    if merge_method not in {"merge", "squash", "rebase"}:
        raise ValueError("merge_method deve ser merge, squash ou rebase")
    require_confirmation(Risk.CRITICAL, confirmation)
    o, r = _org(org), _repo(repo)
    result = await github.merge_pull_request(o, r, int(number), merge_method)
    write_audit("gh_merge_pull_request", {"org": o, "repo": r, "number": number, "merge_method": merge_method, "ok": True})
    return result


# --------------------------------------------------------------------------
# Actions
# --------------------------------------------------------------------------

@mcp.tool()
async def gh_list_workflow_runs(repo: str, workflow: str | None = None, page: int = 1, per_page: int = 30, org: str | None = None) -> Any:
    """Lista execuções de workflow. `workflow` pode ser o nome do arquivo (ex: ci.yml) ou omitido para todas."""
    o, r = _org(org), _repo(repo)
    p, limit = max(1, int(page)), max(1, min(int(per_page), 100))
    return await github.list_workflow_runs(o, r, workflow, p, limit)


@mcp.tool()
async def gh_get_workflow_run(repo: str, run_id: int, method: str = "status", org: str | None = None) -> Any:
    """Consulta uma execução de workflow. method: status|jobs."""
    if method not in {"status", "jobs"}:
        raise ValueError("method deve ser status ou jobs")
    return await github.get_workflow_run(_org(org), _repo(repo), int(run_id), method)


@mcp.tool()
async def gh_trigger_workflow(repo: str, workflow_id: str, ref: str = "main", inputs_json: str | dict[str, Any] | None = None, org: str | None = None, confirmation: str | None = None) -> Any:
    """Dispara um workflow_dispatch. workflow_id pode ser o nome do arquivo (ex: deploy.yml) ou o ID numérico. Exige confirmation='CONFIRMO'."""
    require_confirmation(Risk.CRITICAL, confirmation)
    o, r = _org(org), _repo(repo)
    inputs = _json_arg(inputs_json)
    result = await github.trigger_workflow(o, r, workflow_id, _branch(ref), inputs)
    write_audit("gh_trigger_workflow", {"org": o, "repo": r, "workflow_id": workflow_id, "ref": ref, "ok": True})
    return result


# --------------------------------------------------------------------------
# Actions secrets / variables
# --------------------------------------------------------------------------

@mcp.tool()
async def gh_list_actions_secrets(repo: str, org: str | None = None) -> Any:
    """Lista nomes de secrets de Actions do repositório. A API do GitHub nunca retorna valores."""
    return await github.list_actions_secrets(_org(org), _repo(repo))


@mcp.tool()
async def gh_set_actions_secret(repo: str, name: str, value: str, org: str | None = None, confirmation: str | None = None) -> Any:
    """Cria/atualiza um secret de Actions. O valor é criptografado com a chave pública do repositório antes de sair desta tool e nunca é registrado em auditoria. Exige confirmation='CONFIRMO'."""
    require_confirmation(Risk.CRITICAL, confirmation)
    o, r, n = _org(org), _repo(repo), _secret_name(name)
    result = await github.set_actions_secret(o, r, n, value)
    write_audit("gh_set_actions_secret", {"org": o, "repo": r, "name": n, "value": "[REDACTED]", "ok": True})
    return {"ok": True, "repo": r, "name": n}


@mcp.tool()
async def gh_remove_actions_secret(repo: str, name: str, org: str | None = None, confirmation: str | None = None) -> Any:
    """Remove um secret de Actions. Exige confirmation='CONFIRMO_DESTRUTIVO'."""
    require_confirmation(Risk.DESTRUCTIVE, confirmation)
    o, r, n = _org(org), _repo(repo), _secret_name(name)
    result = await github.remove_actions_secret(o, r, n)
    write_audit("gh_remove_actions_secret", {"org": o, "repo": r, "name": n, "ok": True})
    return result


@mcp.tool()
async def gh_list_actions_variables(repo: str, org: str | None = None) -> Any:
    """Lista variáveis (não-secretas) de Actions do repositório, com valores — variáveis são explicitamente não-sensíveis por design da API do GitHub."""
    return await github.list_actions_variables(_org(org), _repo(repo))


@mcp.tool()
async def gh_set_actions_variable(repo: str, name: str, value: str, org: str | None = None, confirmation: str | None = None) -> Any:
    """Cria/atualiza uma variável (não-secreta) de Actions. Exige confirmation='CONFIRMO'."""
    require_confirmation(Risk.CRITICAL, confirmation)
    o, r, n = _org(org), _repo(repo), _secret_name(name)
    result = await github.set_actions_variable(o, r, n, value)
    write_audit("gh_set_actions_variable", {"org": o, "repo": r, "name": n, "ok": True})
    return result


@mcp.tool()
async def gh_remove_actions_variable(repo: str, name: str, org: str | None = None, confirmation: str | None = None) -> Any:
    """Remove uma variável de Actions. Exige confirmation='CONFIRMO_DESTRUTIVO'."""
    require_confirmation(Risk.DESTRUCTIVE, confirmation)
    o, r, n = _org(org), _repo(repo), _secret_name(name)
    result = await github.remove_actions_variable(o, r, n)
    write_audit("gh_remove_actions_variable", {"org": o, "repo": r, "name": n, "ok": True})
    return result


# --------------------------------------------------------------------------
# Colaboradores e membros da organização
# --------------------------------------------------------------------------

@mcp.tool()
async def gh_list_org_members(org: str | None = None, page: int = 1, per_page: int = 30) -> Any:
    """Lista membros da organização."""
    o = _org(org)
    p, limit = max(1, int(page)), max(1, min(int(per_page), 100))
    return await github.list_org_members(o, p, limit)


@mcp.tool()
async def gh_get_collaborator_permission(repo: str, username: str, org: str | None = None) -> Any:
    """Consulta o nível de permissão de um usuário sobre um repositório."""
    return await github.get_collaborator_permission(_org(org), _repo(repo), _username(username))


@mcp.tool()
async def gh_add_repo_collaborator(repo: str, username: str, permission: str = "push", org: str | None = None, confirmation: str | None = None) -> Any:
    """Adiciona/atualiza um colaborador no repositório. permission: pull|triage|push|maintain|admin. Exige confirmation='CONFIRMO'."""
    if permission not in {"pull", "triage", "push", "maintain", "admin"}:
        raise ValueError("permission inválida")
    require_confirmation(Risk.CRITICAL, confirmation)
    o, r, u = _org(org), _repo(repo), _username(username)
    result = await github.add_collaborator(o, r, u, permission)
    write_audit("gh_add_repo_collaborator", {"org": o, "repo": r, "username": u, "permission": permission, "ok": True})
    return result


@mcp.tool()
async def gh_remove_repo_collaborator(repo: str, username: str, org: str | None = None, confirmation: str | None = None) -> Any:
    """Remove um colaborador do repositório. Exige confirmation='CONFIRMO_DESTRUTIVO'."""
    require_confirmation(Risk.DESTRUCTIVE, confirmation)
    o, r, u = _org(org), _repo(repo), _username(username)
    result = await github.remove_collaborator(o, r, u)
    write_audit("gh_remove_repo_collaborator", {"org": o, "repo": r, "username": u, "ok": True})
    return result


@mcp.tool()
async def gh_invite_org_member(username: str, role: str = "member", org: str | None = None, confirmation: str | None = None) -> Any:
    """Convida (ou atualiza o papel de) um membro da organização. role: member|admin. Exige confirmation='CONFIRMO'."""
    if role not in {"member", "admin"}:
        raise ValueError("role deve ser member ou admin")
    require_confirmation(Risk.CRITICAL, confirmation)
    o, u = _org(org), _username(username)
    result = await github.set_org_membership(o, u, role)
    write_audit("gh_invite_org_member", {"org": o, "username": u, "role": role, "ok": True})
    return result


@mcp.tool()
async def gh_remove_org_member(username: str, org: str | None = None, confirmation: str | None = None) -> Any:
    """Remove um membro da organização (perde acesso a todos os repositórios privados). Exige confirmation='CONFIRMO_DESTRUTIVO'."""
    require_confirmation(Risk.DESTRUCTIVE, confirmation)
    o, u = _org(org), _username(username)
    result = await github.remove_org_member(o, u)
    write_audit("gh_remove_org_member", {"org": o, "username": u, "ok": True})
    return result


# --------------------------------------------------------------------------
# Break-glass
# --------------------------------------------------------------------------

@mcp.tool()
async def gh_api_call(method: str, path: str, body_json: str | dict[str, Any] | list[Any] | None = None, confirmation: str | None = None) -> Any:
    """BREAK-GLASS: chamada direta à API REST do GitHub para endpoint ainda sem tool semântica. GET é leitura; qualquer outro método exige confirmation='BREAK_GLASS'. Exige GITHUB_ALLOW_BREAK_GLASS=true."""
    method_u = method.upper().strip()
    if method_u != "GET":
        if not settings.allow_break_glass:
            raise PermissionError("Break-glass está desabilitado por GITHUB_ALLOW_BREAK_GLASS=false")
        require_confirmation(Risk.BREAK_GLASS, confirmation)
    body = _json_arg(body_json)
    result = await github.request_ok(method_u, path, json=body)
    write_audit("gh_api_call", {"method": method_u, "path": path, "ok": True})
    return result


def main() -> None:
    transport = settings.mcp_transport.strip().lower()
    if transport not in {"stdio", "sse", "streamable-http"}:
        raise RuntimeError(f"MCP_TRANSPORT inválido: {transport}")
    mcp.run(transport=transport)


if __name__ == "__main__":
    main()
