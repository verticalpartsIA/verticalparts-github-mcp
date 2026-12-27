# 04 — SDD — VerticalParts GitHub MCP

Versão: 2026-09-19
Status: canônico
Objetivo: descrever arquitetura, componentes, fluxos, contratos técnicos, segurança e evolução.

---

## 1. Visão geral

~~~text
Claude / Claude Code / outro cliente MCP
                |
                | HTTPS + MCP Streamable HTTP (quando publicado)
                v
        Nginx / Gateway público
        TLS + X-API-Key
                |
                | loopback
                v
     VerticalParts GitHub MCP (FastMCP)
                |
                v
      GitHub App auth (JWT -> installation token)
                |
                v
          api.github.com (REST)
                |
                v
   Organização verticalpartsIA (repos, issues,
   PRs, Actions, membros)
~~~

## 2. Componentes

### 2.1 FastMCP server — `src/verticalparts_github_mcp/server.py`
Registra as 42 tools, valida argumentos, aplica classificação de risco, chama o client GitHub, escreve auditoria.

### 2.2 Settings — `config.py`
Carrega `.env`: transporte/bind MCP, App ID, caminho da chave privada, installation ID, base da API, org padrão, paths de registro/políticas/auditoria, flag de break-glass.

### 2.3 GitHub App auth — `github_app.py`
- `_build_jwt()`: assina um JWT RS256 com `iss=App ID`, `iat`/`exp` (TTL ≤ 10min), usando a chave privada do App.
- `get_installation_token()`: troca o JWT por um installation access token via `POST /app/installations/{id}/access_tokens`; cacheia em memória (`_CachedToken`) e renova quando faltam menos de 5 minutos para expirar, ou sob demanda (`force_refresh`).

Testado (2026-09-19) contra `api.github.com` real com a chave do App `verticalparts-github-mcp` (App ID `5003128`): JWT assinado, trocado por installation token via `POST /app/installations/163064449/access_tokens`, token usado com sucesso em chamadas subsequentes.

### 2.4 GitHub client — `github_client.py`
Wrapper semântico sobre a API REST v3 (`api.github.com`), um método por operação (mesmo idioma do `hostinger.py` do infra-mcp). Renova o token automaticamente em caso de 401 (`retry_on_401`).

**Exceção deliberada**: `get_app()` (usado por `gh_whoami`) não passa pelo fluxo normal de `_headers()`/installation token — monta o header de autenticação com o JWT do App diretamente. `GET /app` é o único endpoint da API REST do GitHub que exige autenticação como o App em si (não como uma instalação); enviar o installation token ali resulta em `401 "A JSON web token could not be decoded"`, porque um installation token não tem formato de JWT. Bug real encontrado no primeiro teste de homologação (2026-09-19) e corrigido no commit `05d805c`.

Ponto sensível: `set_actions_secret` busca a chave pública do repositório (`GET .../actions/secrets/public-key`), criptografa o valor com `nacl.public.SealedBox` (libsodium) e só então envia (`PUT .../actions/secrets/{name}`) — o valor em texto claro nunca trafega sem estar dentro do payload cifrado esperado pela API. Testado localmente com um par de chaves gerado ad-hoc: criptografar e decriptar de volta preserva o valor original.

### 2.5 Registry — `registry.py`
Lê `config/repos.yaml` (privado, ignorado pelo Git): criticidade e notas por repositório. Não é cache de estado — é contexto para julgamento de risco.

### 2.6 Safety — `safety.py`
Idêntico em espírito ao do infra-mcp: `Risk` (READ/OPERATIONAL/CRITICAL/DESTRUCTIVE/BREAK_GLASS) e `require_confirmation`.

### 2.7 Audit — `audit.py`
Idêntico em espírito ao do infra-mcp: um registro JSONL por mutação, com redação automática de campos cujo nome sugira segredo (`TOKEN`, `SECRET`, `PASSWORD`, `API_KEY`, `PRIVATE_KEY`, `AUTHORIZATION`, `VALUE`).

### 2.8 Gateway Nginx (quando publicado)
Mesmo padrão do infra-mcp: HTTPS, X-API-Key, proxy para loopback, porta interna nunca publicada diretamente.

### 2.9 systemd (quando publicado)
`verticalparts-github-mcp.service`, usuário dedicado `github-mcp`, `EnvironmentFile=.env`.

## 3. Dados de configuração

### 3.1 `.env`
Nunca versionar. Contém App ID, caminho da chave privada, installation ID — não a chave em si (a chave fica em arquivo `.pem` separado, também fora do Git).

### 3.2 `config/repos.yaml`
Ver `02_SPEC` seção 5 para o contrato.

### 3.3 `config/policies.yaml`
Strings de confirmação e notas operacionais (ex.: recusa de apagar branch padrão).

## 4. Fluxo de autenticação (detalhado)

~~~text
Tool call chega no server.py
  |
  v
github_client.request()
  |
  v
github_app.get_installation_token()
  |
  +-- token em cache e válido? -> usa
  |
  +-- senão:
       |
       v
     _build_jwt() (assina com a chave privada do App)
       |
       v
     POST /app/installations/{id}/access_tokens (com o JWT como Bearer)
       |
       v
     cacheia o installation token (~1h) e usa
  |
  v
Requisição real à API (Bearer = installation token)
  |
  v
Se 401 -> força refresh do token e tenta uma vez mais
~~~

## 5. Fluxo — definir um secret do Actions

~~~text
gh_set_actions_secret(repo, name, value, confirmation="CONFIRMO")
  |
  v
require_confirmation(CRITICAL, "CONFIRMO")
  |
  v
GET .../actions/secrets/public-key  (chave pública do repositório)
  |
  v
nacl.SealedBox(chave_pública).encrypt(value)
  |
  v
PUT .../actions/secrets/{name}  (encrypted_value, key_id)
  |
  v
audit: {"name": name, "value": "[REDACTED]"}  -- valor nunca gravado
~~~

## 6. Segurança em camadas

1. HTTPS (quando publicado);
2. X-API-Key no gateway (quando publicado);
3. GitHub App com permissões granulares (não PAT de conta pessoal);
4. tool semântica com validação de input;
5. classificação de risco;
6. confirmação explícita;
7. bloqueio de path/arquivo tipicamente secreto;
8. criptografia client-side de secrets do Actions antes de sair da tool;
9. audit com redação automática;
10. break-glass off por padrão.

## 7. Threat model

### T-001 — chave privada do GitHub App vazada
Risco: acesso total às permissões concedidas ao App em todos os repositórios instalados.
Mitigação: arquivo fora do Git, permissão 600, rotação possível (gerar nova chave no GitHub, revogar a antiga), nunca logar.

### T-002 — installation token vazado
Risco: menor que a chave privada (token de curta duração, ~1h, escopo da instalação).
Mitigação: nunca retornado pela tool, nunca logado; expira sozinho.

### T-003 — X-API-Key do gateway vazada
Mesma mitigação do infra-mcp: rotação, arquivo root-only, TLS.

### T-004 — LLM apaga repositório/branch/membro errado
Mitigação: descoberta obrigatória antes de mutar, `config/repos.yaml` para criticidade, confirmação explícita com alvo nomeado, recusa hardcoded de apagar branch padrão.

### T-005 — secret do Actions exposto em log/auditoria
Mitigação: `audit.py` redige por nome de campo; `gh_set_actions_secret` nunca retorna nem loga o valor recebido, só confirma nome+repo.

### T-006 — merge de PR com CI vermelho sem o operador saber
Mitigação: instrução explícita (`03_INSTRUCTIONS` seção 9) para checar status de CI antes de merge.

### T-007 — LLM assume que `verticalpartsIA` é organização e tenta operação de membro
Risco: chamar `gh_list_org_members`/`gh_invite_org_member`/`gh_remove_org_member` contra uma conta pessoal retorna erro (404) — não é destrutivo, mas gera confusão e trabalho perdido se a LLM insistir sem entender por quê.
Mitigação: `01_RAG` RAG-003A e `CLAUDE.md` documentam explicitamente que é conta pessoal; se essas tools falharem com 404, a causa mais provável é essa, não um bug novo.

## 8. Estado de implementação (2026-09-19)

Implementado e testado localmente: todas as 38 tools, validação de input, gating de confirmação, JWT, criptografia de secrets.

**Homologado contra a API real do GitHub** (App ID `5003128`, installation `163064449`, `@verticalpartsIA`): autenticação (JWT → installation token), leitura (35 repositórios), escrita real com validação e reversão (criar → ler → fechar issue de teste em `verticalparts-github-mcp#1`). Um bug real foi encontrado e corrigido nesse processo (`get_app()`, ver seção 2.3/2.4).

Descoberta estrutural: `verticalpartsIA` é conta de usuário, não organização — tools de "membro de organização" ficam sem efeito prático até/se isso mudar (ver seção 7, T-007, e `01_RAG` RAG-003A).

Não implementado/não testado ainda: deploy como serviço systemd + Nginx público; teste do protocolo MCP em si via HTTP real (`initialize`/`tools/list`/`tools/call`). Ver `00_READ_FIRST` seção 5.

## 9. Evolução futura (backlog, não implementado)

- GraphQL para Projects/Discussions (a API REST cobre o escopo atual pedido; Projects v2 e Discussions são GraphQL-only na API do GitHub);
- rulesets de repositório (mais expressivos que branch protection clássica);
- code scanning / dependabot alerts (leitura);
- rotação assistida da chave privada do GitHub App;
- redução de escopo de permissões do GitHub App por ambiente (ex.: instalação separada só-leitura para um caso de uso específico).

## 10. Referências

GitHub REST API: https://docs.github.com/en/rest
GitHub Apps: https://docs.github.com/en/apps
Encrypting secrets for Actions: https://docs.github.com/en/rest/actions/secrets
Servidor MCP oficial do GitHub (referência de padrão de tools): https://github.com/github/github-mcp-server
