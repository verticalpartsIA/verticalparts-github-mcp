# 01 — RAG CANÔNICO — VerticalParts GitHub MCP

Versão: 2026-09-19
Classificação: conhecimento operacional canônico
Objetivo: recuperação contextual para LLMs, agentes MCP, Claude, Claude Code e automações que administram o GitHub da VerticalParts.

---

## RAG-000 — Regra de uso

Consultas que devem recuperar este RAG incluem: repositório, repo, branch, pull request, PR, merge, issue, workflow, Actions, secret, variável de ambiente do GitHub, membro da organização, colaborador, permissão, GitHub App, deploy via Actions.

---

## RAG-001 — Missão

O VerticalParts GitHub MCP transforma intenção operacional sobre o GitHub da organização `verticalpartsIA` em ação segura, auditável e reversível quando possível — a mesma missão do `verticalparts-infrastructure-mcp`, aplicada ao GitHub.

## RAG-002 — Hierarquia de verdade

1. Estado vivo observado via API real do GitHub.
2. `config/repos.yaml` do runtime (criticidade/contexto, não cache de estado).
3. Código do MCP.
4. Documentação canônica numerada da raiz.
5. Memória de conversa.

## RAG-003 — Topologia (ver 00_READ_FIRST seção 4 para o relato completo de homologação)

GitHub MCP:
- rodando hoje: local (stdio) em `/opt/verticalparts-github-mcp` na VPS, usuário de serviço `github-mcp`
- endpoint público planejado (falta deploy): `https://github-mcp.vpsistema.com/mcp`
- transporte: Streamable HTTP
- autenticação pública: X-API-Key no gateway/Nginx
- bind interno planejado: `127.0.0.1:8021`
- serviço: `verticalparts-github-mcp.service`
- autenticação com o GitHub: App dedicado `verticalparts-github-mcp`, App ID `5003128`, instalado em `@verticalpartsIA`

Conta administrada: `@verticalpartsIA` (35 repositórios em 2026-09-19; ver `gh_list_repos`/`gh_whoami` para a lista real e atual — não copiar essa contagem para o futuro sem reconferir).

## RAG-003A — `verticalpartsIA` é conta pessoal, não organização

Descoberto durante a criação do GitHub App (2026-09-19): `verticalpartsIA` é uma conta de usuário do GitHub, não uma organização. Isso não muda nada do modelo de risco/confirmação, mas muda o que funciona de verdade:

- Endpoints de organização (`/orgs/{org}/members`, `/orgs/{org}/memberships/{user}`) não existem para conta pessoal → `gh_list_org_members`, `gh_invite_org_member`, `gh_remove_org_member` retornam erro (404) se chamados. O código continua existindo (não remover sem o operador pedir), mas não considere essas tools disponíveis na prática até/se a conta virar organização.
- Endpoints por repositório (`gh_add_repo_collaborator`, `gh_remove_repo_collaborator`, `gh_get_collaborator_permission`) funcionam normalmente — colaborador de repositório não depende de organização.
- Se o operador perguntar "gerencia membro da organização", explique essa limitação antes de tentar — não simule que funciona.
- `gh_list_repos` também dependia de `/orgs/{org}/repos` e sofria do mesmo 404 — já corrigido (`list_org_repos` cai para `/installation/repositories` filtrado por dono, commit `3121f0d`). Lição para qualquer tool nova: **nunca** trocar `/orgs/{org}/...` por `/users/{org}/...` como correção automática sem testar contra a API real — `/users/{login}/repos` com installation token só devolve repositórios públicos, e trocar silenciosamente esconderia todo repositório privado. `/installation/repositories` é a fonte de verdade certa para "quais repositórios este App enxerga", com ou sem organização.

## RAG-004 — Diferença entre este MCP e o conector GitHub genérico

O conector GitHub genérico (`github/github-mcp-server`, usado hoje pelo Claude Code) dá acesso amplo sem confirmação por risco: não existe diferença de fricção entre listar PRs e apagar um repositório. Este MCP adiciona exatamente essa camada. Não confundir os dois ao decidir qual usar: para operação casual de leitura/PR/review em uma sessão de desenvolvimento, o conector genérico continua fazendo sentido; para automações e operações administrativas de maior risco (criar/apagar repositório, secrets, membros da org), prefira este MCP quando ele estiver homologado.

## RAG-005 — Catálogo de tools (42, ver README.md para a lista com uma linha por tool)

Categorias: contexto, repositórios, arquivos, issues, pull requests, discussions, Actions (workflows), Actions secrets/variáveis, membros/colaboradores, break-glass.

Padrão de tool combinada com `method`: `gh_get_pull_request(repo, number, method=get|files|commits|reviews)`, `gh_get_workflow_run(repo, run_id, method=status|jobs)` — mesmo padrão usado em `hostinger_api_call`/`docker_compose_action` no infra-mcp, inspirado no padrão do servidor oficial do GitHub (`pull_request_read` com múltiplos métodos).

## RAG-006 — Política de risco

READ: sem confirmação. Exemplos: `gh_list_repos`, `gh_get_repo`, `gh_list_branches`, `gh_get_file_contents`, `gh_list_issues`, `gh_get_issue`, `gh_list_pull_requests`, `gh_get_pull_request`, `gh_list_discussions`, `gh_get_discussion`, `gh_list_discussion_comments`, `gh_list_workflow_runs`, `gh_get_workflow_run`, `gh_list_actions_secrets` (só nomes), `gh_list_actions_variables`, `gh_list_org_members`, `gh_get_collaborator_permission`, `gh_whoami`, `gh_list_registered_repos`.

CRITICAL (`CONFIRMO`): `gh_create_repo`, `gh_archive_repo`, `gh_create_branch`, `gh_set_branch_protection`, `gh_commit_file`, `gh_create_issue`, `gh_comment_issue`, `gh_comment_discussion`, `gh_create_pull_request`, `gh_merge_pull_request`, `gh_trigger_workflow`, `gh_set_actions_secret`, `gh_set_actions_variable`, `gh_add_repo_collaborator`, `gh_invite_org_member`.

DESTRUCTIVE (`CONFIRMO_DESTRUTIVO`): `gh_delete_repo`, `gh_delete_branch` (recusa main/master mesmo assim), `gh_delete_file`, `gh_remove_actions_secret`, `gh_remove_actions_variable`, `gh_remove_repo_collaborator`, `gh_remove_org_member`.

BREAK_GLASS: `gh_api_call` para método != GET, exige `GITHUB_ALLOW_BREAK_GLASS=true` além da confirmação.

## RAG-007 — Segredos

Segredo nunca é conteúdo de RAG nem de resposta ao usuário.

- Chave privada do GitHub App: fica no host, fora do Git, permissão restrita (600).
- `X-API-Key` do gateway: mesmo padrão do infra-mcp — arquivo root-only autorizado no host, documentar comando de recuperação, nunca o valor.
- Secrets do Actions: a API do GitHub nunca os retorna; `gh_list_actions_secrets` só traz nomes. `gh_set_actions_secret` criptografa o valor com a chave pública do repositório (sealed box) antes de qualquer chamada de rede — o valor em texto claro nunca é logado nem aparece na auditoria (`[REDACTED]`).
- Variáveis do Actions (`gh_list_actions_variables`/`gh_set_actions_variable`) **não** são secretas por design da própria API do GitHub — podem ser lidas com valor normalmente, mas ainda assim não devem ser usadas para guardar segredo (isso seria mau uso da feature, não deste MCP).

## RAG-008 — Repositórios críticos conhecidos (ver config/repos.yaml para a lista real e atualizada)

`005_vpclick`: produção via Docker na VPS, deploy real é o workflow `.github/workflows/deploy-vps.yml` — mexer em secrets/variáveis desse repo pode quebrar deploy de produção no próximo run.

`003_requisicoes`: produção no Shared Hosting Hostinger via auto-deploy Git — mudanças na branch `main` vão para produção sem passo de review adicional além do que o próprio fluxo de PR já garante.

`verticalparts-infrastructure-mcp`: código do MCP de infraestrutura, já rodando em produção na VPS — mudanças aqui precisam do fluxo de deploy próprio dele (`05_RUNBOOK` PARTE G daquele repositório), não deste.

## RAG-009 — Anti-padrões

Nunca como padrão:
- apagar repositório sem confirmar 2x o nome exato e o motivo;
- apagar branch `main`/`master` (a tool já recusa, mas não tente contornar);
- reutilizar um secret de um repositório em outro sem entender se faz sentido;
- assumir que "variável" e "secret" do Actions são a mesma coisa — variável é pública por design, secret não;
- remover membro da organização sem confirmar que a pessoa realmente deve perder acesso a todos os repositórios privados;
- usar `gh_api_call` (break-glass) quando existe tool semântica equivalente;
- declarar este MCP "em produção" sem evidência de chamada real contra a API do GitHub.

## RAG-010 — Quando parar

Pedir clarificação se:
- o nome do repositório/branch/usuário é ambíguo e a leitura não resolve;
- uma operação destrutiva não tem alvo exato confirmado pelo operador;
- não há estratégia de recuperação para uma operação (ex.: apagar repositório sem saber se há necessidade de backup externo antes — GitHub não tem "lixeira" para repositórios apagados além de uma janela curta);
- o pedido contradiz `config/repos.yaml` (ex.: pedir para apagar um repo marcado `critical`) sem justificativa explícita.

Não perguntar o que pode ser descoberto por leitura segura da API.
