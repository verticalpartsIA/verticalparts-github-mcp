# VerticalParts GitHub MCP

MCP corporativo para administração do GitHub da VerticalParts por LLMs — repositórios, issues, pull requests, Actions (workflows, secrets, variáveis) e membros da organização — com confirmação proporcional ao risco, auditoria e autenticação via GitHub App dedicado.

Status: **homologado em produção**. Endpoint público no ar em `https://github-mcp.vpsistema.com/mcp` (Nginx + TLS + X-API-Key), serviço systemd `verticalparts-github-mcp.service`. GitHub App `verticalparts-github-mcp` (App ID `5003128`) instalado em `@verticalpartsIA` (conta pessoal, não organização — ver nota abaixo) com acesso a 35 repositórios. Testado via HTTPS público com o protocolo MCP real (`initialize`, `tools/list` com as 38 tools, auth 401/200). Ver `00_READ_FIRST_GITHUB_MCP.md` seção 4 para a evidência completa.

**Nota de topologia**: `verticalpartsIA` é uma conta de usuário do GitHub, não uma organização. As tools de "membro de organização" (`gh_list_org_members`, `gh_invite_org_member`, `gh_remove_org_member`) existem no código mas não funcionam contra essa conta hoje (a API do GitHub não tem esse conceito para conta pessoal) — ficam prontas para o caso de a conta ser convertida em organização no futuro.

Este projeto é o segundo de uma família de MCPs administrativos da VerticalParts. O primeiro é [`verticalparts-infrastructure-mcp`](https://github.com/verticalpartsIA/verticalparts-infrastructure-mcp) (VPS + Hostinger) — mesma filosofia de governança, mesmo padrão de código.

---

## Por que este projeto existe

O conector GitHub genérico (usado hoje pelo Claude Code e outros clientes MCP) dá acesso amplo de leitura/escrita ao GitHub, mas **não tem nenhum modelo de confirmação por risco**: não existe distinção entre "listar PRs" e "apagar repositório" — ambos são só uma chamada de tool. Este projeto adiciona essa camada de governança por cima da API do GitHub, no mesmo padrão já usado para a infraestrutura VPS/Hostinger: classificação de risco (`READ`/`CRITICAL`/`DESTRUCTIVE`/`BREAK_GLASS`), confirmação explícita proporcional, auditoria sem segredo e um registro de criticidade por repositório.

## O que o MCP cobre

1. **Repositórios** — listar, consultar, criar, arquivar, apagar; branches; proteção de branch.
2. **Arquivos** — ler, criar/atualizar (commit direto), apagar.
3. **Issues** — listar, consultar, criar, comentar.
4. **Pull Requests** — listar, consultar (diff/commits/reviews), criar, merge.
5. **Actions** — listar/disparar workflows, consultar execuções e logs.
6. **Secrets e variáveis de Actions** — criar/remover secrets (valor nunca sai em texto claro, criptografado com a chave pública do repositório antes de qualquer chamada à API), criar/remover variáveis não-secretas.
7. **Membros e colaboradores** — convidar/remover membro da organização, adicionar/remover colaborador de repositório, consultar permissões.
8. **Break-glass** — chamada direta à API REST do GitHub para o que ainda não tem tool semântica, desabilitado por padrão.

## Leia primeiro

A documentação canônica está na raiz, em ordem:

1. [00_READ_FIRST_GITHUB_MCP.md](./00_READ_FIRST_GITHUB_MCP.md)
2. [03_INSTRUCTIONS_LLM_GITHUB_MCP_VERTICALPARTS.md](./03_INSTRUCTIONS_LLM_GITHUB_MCP_VERTICALPARTS.md)
3. [01_RAG_GITHUB_MCP_VERTICALPARTS.md](./01_RAG_GITHUB_MCP_VERTICALPARTS.md)
4. [02_SPEC_GITHUB_MCP_VERTICALPARTS.md](./02_SPEC_GITHUB_MCP_VERTICALPARTS.md)
5. [04_SDD_GITHUB_MCP_VERTICALPARTS.md](./04_SDD_GITHUB_MCP_VERTICALPARTS.md)
6. [05_RUNBOOK_COPY_PASTE_SETUP_AND_RECOVERY.md](./05_RUNBOOK_COPY_PASTE_SETUP_AND_RECOVERY.md)

## Catálogo de tools (42)

Contexto: `gh_whoami`, `gh_list_registered_repos`

Repositórios: `gh_list_repos`, `gh_get_repo`, `gh_create_repo`, `gh_archive_repo`, `gh_delete_repo`, `gh_list_branches`, `gh_create_branch`, `gh_delete_branch`, `gh_set_branch_protection`

Arquivos: `gh_get_file_contents`, `gh_commit_file`, `gh_delete_file`

Issues: `gh_list_issues`, `gh_get_issue`, `gh_create_issue`, `gh_comment_issue`

Discussions (exige a permissão `Discussions: Read and write` no App): `gh_list_discussions`, `gh_get_discussion`, `gh_list_discussion_comments`, `gh_comment_discussion`

Pull requests: `gh_list_pull_requests`, `gh_get_pull_request`, `gh_create_pull_request`, `gh_merge_pull_request`

Actions: `gh_list_workflow_runs`, `gh_get_workflow_run`, `gh_trigger_workflow`

Secrets/variáveis: `gh_list_actions_secrets`, `gh_set_actions_secret`, `gh_remove_actions_secret`, `gh_list_actions_variables`, `gh_set_actions_variable`, `gh_remove_actions_variable`

Colaboradores (funcionais): `gh_get_collaborator_permission`, `gh_add_repo_collaborator`, `gh_remove_repo_collaborator`

Membros de organização (código presente, **não funcional** hoje — `verticalpartsIA` é conta pessoal, não organização): `gh_list_org_members`, `gh_invite_org_member`, `gh_remove_org_member`

Break-glass: `gh_api_call`

## Autenticação — GitHub App

Diferente de um PAT, o GitHub App fica ligado à organização (não a uma conta pessoal), tem permissões granulares por recurso, gera tokens de instalação de curta duração (~1h, renovados automaticamente pelo código) e a auditoria do GitHub mostra "o App fez isso", não uma pessoa. Setup completo em `05_RUNBOOK` PARTE A.

## Segurança

Nunca versionar:
- chave privada do GitHub App (`.pem`);
- `X-API-Key` do gateway deste MCP;
- valores de secrets do Actions (a própria API do GitHub também nunca os retorna).

Arquivos reais ignorados pelo Git: `.env`, `config/repos.yaml`, `config/github-app-private-key.pem`, `secrets/`, `data/`.

Confirmações:
- `CONFIRMO` — crítico;
- `CONFIRMO_DESTRUTIVO` — destrutivo (`gh_delete_repo`, `gh_delete_branch`, `gh_delete_file`, `gh_remove_actions_secret`, `gh_remove_actions_variable`, `gh_remove_repo_collaborator`, `gh_remove_org_member`);
- `BREAK_GLASS` — `gh_api_call` em método diferente de GET, com `GITHUB_ALLOW_BREAK_GLASS=true`.

## Desenvolvimento

~~~bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e .
cp .env.example .env
cp config/repos.example.yaml config/repos.yaml
verticalparts-github-mcp
~~~

## Claude

Conector (já homologado, pronto para uso):

Nome: VerticalParts GitHub
URL: `https://github-mcp.vpsistema.com/mcp`
Autenticação: Sem login
Header: `X-API-Key`
