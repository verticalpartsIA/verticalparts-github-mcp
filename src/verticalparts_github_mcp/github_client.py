from __future__ import annotations

import base64
from typing import Any

import httpx
from nacl import encoding, public

from .config import settings
from .github_app import github_app_auth

API_VERSION = "2022-11-28"


class GitHubClient:
    async def _headers(self) -> dict[str, str]:
        token = await github_app_auth.get_installation_token()
        return {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": API_VERSION,
        }

    async def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json: dict[str, Any] | None = None,
        retry_on_401: bool = True,
    ) -> httpx.Response:
        url = path if path.startswith("http") else f"{settings.github_api_base}{path}"
        headers = await self._headers()
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.request(method, url, headers=headers, params=params, json=json)
        if resp.status_code == 401 and retry_on_401:
            await github_app_auth.get_installation_token(force_refresh=True)
            return await self.request(method, path, params=params, json=json, retry_on_401=False)
        return resp

    async def request_ok(self, method: str, path: str, **kwargs: Any) -> Any:
        resp = await self.request(method, path, **kwargs)
        if resp.status_code >= 400:
            raise RuntimeError(f"GitHub API {method} {path} -> {resp.status_code}: {resp.text[:1000]}")
        if resp.status_code == 204 or not resp.content:
            return {"ok": True, "status": resp.status_code}
        return resp.json()

    # --- whoami / app ---

    async def get_app(self) -> Any:
        # GET /app é autenticado como o App em si (JWT), não como uma instalação —
        # é o único endpoint da API que exige isso; não passa por _headers()/request().
        app_jwt = github_app_auth._build_jwt()
        headers = {
            "Authorization": f"Bearer {app_jwt}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": API_VERSION,
        }
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(f"{settings.github_api_base}/app", headers=headers)
        if resp.status_code >= 400:
            raise RuntimeError(f"GitHub API GET /app -> {resp.status_code}: {resp.text[:1000]}")
        return resp.json()

    async def get_installation_repositories(self, page: int = 1, per_page: int = 100) -> Any:
        return await self.request_ok(
            "GET", "/installation/repositories", params={"page": page, "per_page": per_page}
        )

    # --- repos ---

    async def list_org_repos(self, org: str, page: int, per_page: int) -> Any:
        # GET /orgs/{org}/repos só existe para organização de verdade; para conta de
        # usuário (caso de verticalpartsIA) esse endpoint dá 404. Em vez de trocar
        # para GET /users/{org}/repos (que, testado na prática, só devolve
        # repositórios PÚBLICOS mesmo com o installation token — perderia todo
        # repositório privado silenciosamente), a fonte de verdade correta é
        # sempre a própria lista de repositórios da instalação do App, que
        # inclui privados e não depende de organização existir.
        resp = await self.request("GET", f"/orgs/{org}/repos", params={"page": page, "per_page": per_page, "sort": "updated"})
        if resp.status_code != 404:
            if resp.status_code >= 400:
                raise RuntimeError(f"GitHub API GET /orgs/{org}/repos -> {resp.status_code}: {resp.text[:1000]}")
            return resp.json()

        data = await self.get_installation_repositories(page=page, per_page=per_page)
        repos = data.get("repositories", []) if isinstance(data, dict) else data
        return [r for r in repos if r.get("owner", {}).get("login", "").lower() == org.lower()]

    async def get_repo(self, owner: str, repo: str) -> Any:
        return await self.request_ok("GET", f"/repos/{owner}/{repo}")

    async def create_repo(self, org: str, name: str, private: bool, description: str) -> Any:
        return await self.request_ok(
            "POST",
            f"/orgs/{org}/repos",
            json={"name": name, "private": private, "description": description, "auto_init": True},
        )

    async def delete_repo(self, owner: str, repo: str) -> Any:
        return await self.request_ok("DELETE", f"/repos/{owner}/{repo}")

    async def archive_repo(self, owner: str, repo: str, archived: bool) -> Any:
        return await self.request_ok("PATCH", f"/repos/{owner}/{repo}", json={"archived": archived})

    async def list_branches(self, owner: str, repo: str) -> Any:
        return await self.request_ok("GET", f"/repos/{owner}/{repo}/branches", params={"per_page": 100})

    async def get_branch_ref_sha(self, owner: str, repo: str, branch: str) -> str:
        data = await self.request_ok("GET", f"/repos/{owner}/{repo}/git/ref/heads/{branch}")
        return data["object"]["sha"]

    async def create_branch(self, owner: str, repo: str, branch: str, from_ref: str) -> Any:
        sha = await self.get_branch_ref_sha(owner, repo, from_ref)
        return await self.request_ok(
            "POST", f"/repos/{owner}/{repo}/git/refs", json={"ref": f"refs/heads/{branch}", "sha": sha}
        )

    async def delete_branch(self, owner: str, repo: str, branch: str) -> Any:
        return await self.request_ok("DELETE", f"/repos/{owner}/{repo}/git/refs/heads/{branch}")

    async def set_branch_protection(self, owner: str, repo: str, branch: str, rules: dict[str, Any]) -> Any:
        return await self.request_ok("PUT", f"/repos/{owner}/{repo}/branches/{branch}/protection", json=rules)

    # --- arquivos ---

    async def get_file_contents(self, owner: str, repo: str, path: str, ref: str | None) -> Any:
        params = {"ref": ref} if ref else None
        return await self.request_ok("GET", f"/repos/{owner}/{repo}/contents/{path}", params=params)

    async def commit_file(
        self, owner: str, repo: str, path: str, content_text: str, message: str, branch: str, sha: str | None
    ) -> Any:
        body: dict[str, Any] = {
            "message": message,
            "content": base64.b64encode(content_text.encode("utf-8")).decode("ascii"),
            "branch": branch,
        }
        if sha:
            body["sha"] = sha
        return await self.request_ok("PUT", f"/repos/{owner}/{repo}/contents/{path}", json=body)

    async def delete_file(self, owner: str, repo: str, path: str, message: str, branch: str, sha: str) -> Any:
        return await self.request_ok(
            "DELETE",
            f"/repos/{owner}/{repo}/contents/{path}",
            json={"message": message, "sha": sha, "branch": branch},
        )

    # --- issues ---

    async def list_issues(self, owner: str, repo: str, state: str, page: int, per_page: int) -> Any:
        return await self.request_ok(
            "GET",
            f"/repos/{owner}/{repo}/issues",
            params={"state": state, "page": page, "per_page": per_page},
        )

    async def get_issue(self, owner: str, repo: str, number: int) -> Any:
        return await self.request_ok("GET", f"/repos/{owner}/{repo}/issues/{number}")

    async def create_issue(self, owner: str, repo: str, title: str, body: str, labels: list[str] | None) -> Any:
        payload: dict[str, Any] = {"title": title, "body": body}
        if labels:
            payload["labels"] = labels
        return await self.request_ok("POST", f"/repos/{owner}/{repo}/issues", json=payload)

    async def comment_issue(self, owner: str, repo: str, number: int, body: str) -> Any:
        return await self.request_ok("POST", f"/repos/{owner}/{repo}/issues/{number}/comments", json={"body": body})

    # --- discussions ---
    # Leitura pela API REST; escrita pela mutation GraphQL addDiscussionComment.

    async def list_discussions(self, owner: str, repo: str, page: int, per_page: int) -> Any:
        return await self.request_ok(
            "GET", f"/repos/{owner}/{repo}/discussions", params={"page": page, "per_page": per_page}
        )

    async def get_discussion(self, owner: str, repo: str, number: int) -> Any:
        return await self.request_ok("GET", f"/repos/{owner}/{repo}/discussions/{number}")

    async def list_discussion_comments(self, owner: str, repo: str, number: int, page: int, per_page: int) -> Any:
        return await self.request_ok(
            "GET",
            f"/repos/{owner}/{repo}/discussions/{number}/comments",
            params={"page": page, "per_page": per_page},
        )

    async def comment_discussion(self, owner: str, repo: str, number: int, body: str) -> Any:
        discussion = await self.get_discussion(owner, repo, number)
        query = (
            "mutation($id: ID!, $body: String!) {"
            " addDiscussionComment(input: {discussionId: $id, body: $body}) {"
            " comment { id url body author { login } createdAt } } }"
        )
        result = await self.request_ok(
            "POST", "/graphql", json={"query": query, "variables": {"id": discussion["node_id"], "body": body}}
        )
        # GraphQL responde 200 mesmo quando a operação falha.
        if result.get("errors"):
            raise RuntimeError(f"GitHub GraphQL addDiscussionComment: {str(result['errors'])[:1000]}")
        return result["data"]["addDiscussionComment"]["comment"]

    # --- pull requests ---

    async def list_pull_requests(self, owner: str, repo: str, state: str, page: int, per_page: int) -> Any:
        return await self.request_ok(
            "GET",
            f"/repos/{owner}/{repo}/pulls",
            params={"state": state, "page": page, "per_page": per_page},
        )

    async def get_pull_request(self, owner: str, repo: str, number: int, method: str) -> Any:
        base = f"/repos/{owner}/{repo}/pulls/{number}"
        suffix = {
            "get": "",
            "files": "/files",
            "commits": "/commits",
            "reviews": "/reviews",
        }[method]
        return await self.request_ok("GET", base + suffix)

    async def create_pull_request(
        self, owner: str, repo: str, title: str, head: str, base: str, body: str, draft: bool
    ) -> Any:
        return await self.request_ok(
            "POST",
            f"/repos/{owner}/{repo}/pulls",
            json={"title": title, "head": head, "base": base, "body": body, "draft": draft},
        )

    async def merge_pull_request(self, owner: str, repo: str, number: int, merge_method: str) -> Any:
        return await self.request_ok(
            "PUT", f"/repos/{owner}/{repo}/pulls/{number}/merge", json={"merge_method": merge_method}
        )

    # --- actions ---

    async def list_workflow_runs(self, owner: str, repo: str, workflow: str | None, page: int, per_page: int) -> Any:
        path = (
            f"/repos/{owner}/{repo}/actions/workflows/{workflow}/runs"
            if workflow
            else f"/repos/{owner}/{repo}/actions/runs"
        )
        return await self.request_ok("GET", path, params={"page": page, "per_page": per_page})

    async def get_workflow_run(self, owner: str, repo: str, run_id: int, method: str) -> Any:
        if method == "jobs":
            return await self.request_ok("GET", f"/repos/{owner}/{repo}/actions/runs/{run_id}/jobs")
        return await self.request_ok("GET", f"/repos/{owner}/{repo}/actions/runs/{run_id}")

    async def trigger_workflow(
        self, owner: str, repo: str, workflow_id: str, ref: str, inputs: dict[str, Any] | None
    ) -> Any:
        payload: dict[str, Any] = {"ref": ref}
        if inputs:
            payload["inputs"] = inputs
        return await self.request_ok(
            "POST", f"/repos/{owner}/{repo}/actions/workflows/{workflow_id}/dispatches", json=payload
        )

    # --- actions secrets / variables ---

    async def list_actions_secrets(self, owner: str, repo: str) -> Any:
        return await self.request_ok("GET", f"/repos/{owner}/{repo}/actions/secrets", params={"per_page": 100})

    async def get_actions_public_key(self, owner: str, repo: str) -> Any:
        return await self.request_ok("GET", f"/repos/{owner}/{repo}/actions/secrets/public-key")

    async def set_actions_secret(self, owner: str, repo: str, name: str, value: str) -> Any:
        pub = await self.get_actions_public_key(owner, repo)
        public_key = public.PublicKey(pub["key"].encode("utf-8"), encoding.Base64Encoder())
        sealed_box = public.SealedBox(public_key)
        encrypted = sealed_box.encrypt(value.encode("utf-8"))
        encrypted_value = base64.b64encode(encrypted).decode("ascii")
        return await self.request_ok(
            "PUT",
            f"/repos/{owner}/{repo}/actions/secrets/{name}",
            json={"encrypted_value": encrypted_value, "key_id": pub["key_id"]},
        )

    async def remove_actions_secret(self, owner: str, repo: str, name: str) -> Any:
        return await self.request_ok("DELETE", f"/repos/{owner}/{repo}/actions/secrets/{name}")

    async def list_actions_variables(self, owner: str, repo: str) -> Any:
        return await self.request_ok("GET", f"/repos/{owner}/{repo}/actions/variables", params={"per_page": 100})

    async def set_actions_variable(self, owner: str, repo: str, name: str, value: str) -> Any:
        existing = await self.request("GET", f"/repos/{owner}/{repo}/actions/variables/{name}")
        if existing.status_code == 200:
            return await self.request_ok(
                "PATCH", f"/repos/{owner}/{repo}/actions/variables/{name}", json={"name": name, "value": value}
            )
        return await self.request_ok(
            "POST", f"/repos/{owner}/{repo}/actions/variables", json={"name": name, "value": value}
        )

    async def remove_actions_variable(self, owner: str, repo: str, name: str) -> Any:
        return await self.request_ok("DELETE", f"/repos/{owner}/{repo}/actions/variables/{name}")

    # --- colaboradores / org ---

    async def list_org_members(self, org: str, page: int, per_page: int) -> Any:
        return await self.request_ok("GET", f"/orgs/{org}/members", params={"page": page, "per_page": per_page})

    async def get_collaborator_permission(self, owner: str, repo: str, username: str) -> Any:
        return await self.request_ok("GET", f"/repos/{owner}/{repo}/collaborators/{username}/permission")

    async def add_collaborator(self, owner: str, repo: str, username: str, permission: str) -> Any:
        return await self.request_ok(
            "PUT", f"/repos/{owner}/{repo}/collaborators/{username}", json={"permission": permission}
        )

    async def remove_collaborator(self, owner: str, repo: str, username: str) -> Any:
        return await self.request_ok("DELETE", f"/repos/{owner}/{repo}/collaborators/{username}")

    async def set_org_membership(self, org: str, username: str, role: str) -> Any:
        return await self.request_ok("PUT", f"/orgs/{org}/memberships/{username}", json={"role": role})

    async def remove_org_member(self, org: str, username: str) -> Any:
        return await self.request_ok("DELETE", f"/orgs/{org}/members/{username}")


github = GitHubClient()
