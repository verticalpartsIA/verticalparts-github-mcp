# CLAUDE.md — VerticalParts GitHub MCP

Versão operacional: 2026-09-19
Status: código completo e testado localmente; aguardando criação do GitHub App para homologação end-to-end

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
- testes locais realizados (sem GitHub App real ainda): compile, import + registro das 38 tools sem duplicidade, gating de confirmação (`CONFIRMO`/`CONFIRMO_DESTRUTIVO`/`BREAK_GLASS`) exercitado em casos reais de bloqueio, geração/verificação de JWT RS256 com chave gerada localmente, round-trip completo de criptografia sealed-box (libsodium) para secrets do Actions;
- **não realizado ainda**: nenhuma chamada real à API do GitHub — depende do GitHub App existir (App ID, chave privada, installation ID) e do deploy em um host;
- break-glass (`gh_api_call` para métodos != GET) desabilitado por padrão (`GITHUB_ALLOW_BREAK_GLASS=false`).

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
