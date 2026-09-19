# CLAUDE.md — VerticalParts GitHub MCP

Versão operacional: 2026-09-19
Status: **homologação encerrada**, em produção — endpoint público ativo em `https://github-mcp.vpsistema.com/mcp`. Validado com leitura, escrita crítica completa (branch/arquivo/PR/comentário/issue) e o protocolo MCP em si, tudo contra a API real do GitHub. Ver `00_READ_FIRST` seção 4 para o relato completo.

## Leitura obrigatória

Antes de operar este repositório, leia nesta ordem:

1. `00_READ_FIRST_GITHUB_MCP.md`
2. `03_INSTRUCTIONS_LLM_GITHUB_MCP_VERTICALPARTS.md`
3. `01_RAG_GITHUB_MCP_VERTICALPARTS.md`
4. `02_SPEC_GITHUB_MCP_VERTICALPARTS.md`
5. `04_SDD_GITHUB_MCP_VERTICALPARTS.md`
6. `05_RUNBOOK_COPY_PASTE_SETUP_AND_RECOVERY.md`

Depois consulte: `README.md`, `config/*.example.yaml`, `src/verticalparts_github_mcp/*`.

Irmão deste repositório: `verticalpartsIA/verticalparts-infrastructure-mcp` — mesma filosofia de governança (classificação de risco, confirmação proporcional, auditoria sem segredo), aplicada ao GitHub em vez de VPS/Hostinger. Em caso de dúvida sobre convenção, o repositório de infraestrutura é a referência mais madura (já homologado em produção).

## Missão

Administrar o GitHub da organização `verticalpartsIA` por tools semânticas, com confirmação proporcional ao risco, proteção de segredos (chave privada do App, secrets do Actions) e auditoria — sem exigir que o operador use a UI do GitHub ou memorize comandos de API.

## Hierarquia de verdade

1. estado vivo observado (chamada real à API do GitHub);
2. `config/repos.yaml` do runtime — registro de criticidade/contexto por repositório;
3. código em execução;
4. documentos canônicos numerados;
5. memória de conversa.

`config/repos.yaml` é um registro de **contexto operacional** (criticidade, notas), não um cache de estado — sempre confirme o estado real via API antes de mutações, nunca confie só no registro.

## Estado atual (2026-09-19)

- código completo: 38 tools, todas com validação de input e classificação de risco;
- GitHub App real criado e instalado: App ID `5003128`, slug `verticalparts-github-mcp`, instalado em `@verticalpartsIA` com "All repositories" (35 repos em 2026-09-19);
- **homologado com chamadas reais contra `api.github.com`**: autenticação (JWT → installation token), leitura (lista de repositórios da instalação) e escrita+validação+reversão (criar issue de teste, ler de volta, fechar) — ver `00_READ_FIRST` seção 4 para o relato completo;
- deploy público concluído: `verticalparts-github-mcp.service` (systemd, usuário `github-mcp`, `127.0.0.1:8021`) atrás de Nginx + TLS em `https://github-mcp.vpsistema.com/mcp`, protegido por `X-API-Key`;
- protocolo MCP testado via HTTPS público de verdade: `initialize` (200), `tools/list` (38 tools), auth (401 sem chave / 401 chave errada / 200 chave certa);
- break-glass (`gh_api_call` para métodos != GET) desabilitado por padrão (`GITHUB_ALLOW_BREAK_GLASS=false`).

## Nota de topologia: conta pessoal, não organização

`verticalpartsIA` é uma **conta de usuário do GitHub**, não uma organização — descoberto durante o setup do GitHub App (a tela de instalação mostra "Install on your personal account"). Isso muda o comportamento de qualquer tool de organização:

- `gh_list_org_members`, `gh_invite_org_member`, `gh_remove_org_member`, `set_org_membership` continuam no código, mas os endpoints REST correspondentes (`/orgs/{org}/...`) retornam `404` contra uma conta pessoal — não são bug, são tools que só fazem sentido se essa conta um dia for convertida em organização;
- Colaboradores por repositório (`gh_add_repo_collaborator`, `gh_remove_repo_collaborator`, `gh_get_collaborator_permission`) continuam plenamente funcionais — isso é por repositório, não depende de organização;
- Não tente "corrigir" isso convertendo a conta em organização sem o operador pedir explicitamente — é uma migração irreversível do lado do GitHub, fora do escopo deste MCP.

## Regras obrigatórias

- Não invente nome de repositório, branch, usuário, workflow, secret ou número de PR/issue — descubra por leitura (`gh_list_repos`, `gh_get_repo`, `gh_list_branches`, etc.) antes de mutar.
- Nunca mostre segredos: chave privada do App, `X-API-Key` do gateway, valor de secret do Actions. A própria API do GitHub nunca retorna valor de secret de volta — se algo parecer retornar um valor, é bug, não confie nele.
- `gh_get_file_contents`/`gh_commit_file`/`gh_delete_file` bloqueiam nomes de arquivo tipicamente secretos (`.env`, `id_rsa`, `*.pem`, etc.) — isso é defesa em profundidade, não uma garantia de que o repositório nunca teve segredo commitado por engano; se encontrar um, trate como incidente de segurança, não como uso normal da tool.
- `gh_delete_branch` recusa apagar `main`/`master` mesmo com confirmação — se a intenção for realmente descontinuar o repositório, a tool certa é `gh_delete_repo` (com todo o cuidado que isso exige) ou arquivamento (`gh_archive_repo`, reversível).
- Operação crítica: `CONFIRMO`. Operação destrutiva: `CONFIRMO_DESTRUTIVO`. Break-glass: `BREAK_GLASS` e `GITHUB_ALLOW_BREAK_GLASS=true`.
- Antes de qualquer `CONFIRMO_DESTRUTIVO` em repositório, consultar `config/repos.yaml` para saber a criticidade declarada — um repo `critical` (produção direta) merece mais uma pausa de confirmação explícita com o operador do que um repo `low` (docs/protótipo), mesmo que o mecanismo técnico de confirmação seja o mesmo.
- `gh_set_actions_secret`/`gh_set_actions_variable` em repositórios com deploy via Actions (ex.: `005_vpclick`, workflow `deploy-vps.yml`) podem quebrar produção imediatamente no próximo run — tratar como mudança de infraestrutura, não como edição de texto.
- Depois de mutação, valide o estado final com uma leitura (ex.: `gh_get_repo`, `gh_get_pull_request`, `gh_list_actions_secrets`).
- Mudança estrutural (novo repositório crítico, novo workflow de deploy, novo padrão de proteção de branch) exige atualização de `config/repos.yaml` e desta documentação.

## Continuidade operacional

Setup do zero (criação do GitHub App, instalação, primeiro deploy) está em `05_RUNBOOK_COPY_PASTE_SETUP_AND_RECOVERY.md`.

Nunca deixe uma mudança arquitetural registrada somente em conversa.
