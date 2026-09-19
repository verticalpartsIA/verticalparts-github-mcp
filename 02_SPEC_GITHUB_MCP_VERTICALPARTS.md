# 02 — SPEC — VerticalParts GitHub MCP

Versão: 2026-09-19
Status: canônico
Escopo: requisitos funcionais, não funcionais, contratos operacionais e critérios de aceite.

---

## 1. Objetivo

Permitir que uma LLM administre o GitHub da organização `verticalpartsIA` por intenção — repositórios, arquivos, issues, pull requests, Actions (workflows/secrets/variáveis), membros e colaboradores — com confirmação proporcional ao risco, auditoria e sem expor segredos.

## 2. Fora de escopo por padrão

Não assumir autorização implícita para:
- apagar repositório sem confirmação explícita do alvo exato;
- remover membro da organização;
- sobrescrever branch protegida;
- executar workflow que gere deploy de produção sem confirmar o impacto;
- chamada de API arbitrária fora das tools semânticas (isso é break-glass, contingência).

## 3. Requisitos funcionais

### FR-001 — Descoberta antes de mutação
Nenhuma mutação deve depender de nome de repositório, branch, usuário, número de issue/PR ou workflow inventado. Descobrir por leitura antes.

### FR-002 — Registro de repositórios
`config/repos.yaml` deve permitir registrar por repositório: `criticality`, `description`, `default_branch`, `notes`. Não é fonte de verdade de estado — é contexto para julgamento de risco.

### FR-003 — Repositórios
Suportar: list, get, create, archive/unarchive, delete; branches: list, create, delete (recusa branch padrão), set protection.

Critério de aceite: `gh_delete_branch` deve recusar remover `main`/`master` mesmo com `CONFIRMO_DESTRUTIVO` correto.

### FR-004 — Arquivos
Ler, criar/atualizar (commit direto com `sha` para evitar sobrescrita cega em update), apagar. Bloquear leitura/escrita de nomes de arquivo tipicamente secretos (`.env`, chaves privadas, certificados).

### FR-005 — Issues
List, get, create, comment.

### FR-006 — Pull requests
List, get (com sub-método: diff geral via `files`, `commits`, `reviews`), create, merge (`merge`/`squash`/`rebase`).

### FR-007 — Actions
List/get execuções de workflow (com logs resumidos via jobs), disparar `workflow_dispatch`.

### FR-008 — Actions secrets
List (só nomes — a API do GitHub nunca retorna valor), set (criptografado com sealed box antes de sair da tool), remove. Valor nunca aparece em log de auditoria.

### FR-009 — Actions variables
List, set, remove. Diferente de secret: valor não é sensível por design da própria API, pode ser lido de volta.

### FR-010 — Membros e colaboradores
List membros da org, consultar permissão de colaborador, adicionar/remover colaborador de repositório, convidar/atualizar papel de membro da org, remover membro da org.

**Nota (2026-09-19)**: `verticalpartsIA` é conta de usuário, não organização — a parte "membros da org" desta seção não tem endpoint real para funcionar hoje (a API do GitHub não tem esse conceito para conta pessoal). A parte "colaborador de repositório" funciona normalmente, independe de organização. Ver `01_RAG` RAG-003A.

### FR-011 — Break-glass
`gh_api_call` para qualquer endpoint REST oficial ainda sem wrapper semântico. GET sem confirmação; qualquer outro método exige `GITHUB_ALLOW_BREAK_GLASS=true` e `confirmation='BREAK_GLASS'`.

### FR-012 — Confirmação por risco
READ sem confirmação; CRITICAL exige `CONFIRMO`; DESTRUCTIVE exige `CONFIRMO_DESTRUTIVO`; BREAK_GLASS exige flag + `BREAK_GLASS`.

### FR-013 — Auditoria
Toda mutação registrada (timestamp, tool, alvo, outcome) sem segredo — valor de secret, chave privada do App e `X-API-Key` sempre redigidos.

### FR-014 — Autenticação GitHub App
O MCP deve autenticar via GitHub App: assinar JWT RS256 (`iss`=App ID, TTL ≤ 10min), trocar por installation access token (~1h), cachear em memória e renovar antes de expirar (ou ao receber 401).

### FR-015 — Gateway público
Quando exposto publicamente: HTTPS + Nginx + `X-API-Key`, upstream em loopback, mesmo padrão do `verticalparts-infrastructure-mcp`.

## 4. Requisitos não funcionais

- **Segurança**: segredos fora do Git; break-glass off por padrão; least privilege no GitHub App (permissões granulares por recurso, não "todas").
- **Auditabilidade**: toda mutação rastreável.
- **Reversibilidade**: priorizar operações reversíveis (`archive` em vez de `delete` quando a intenção permitir); quando a operação for inerentemente irreversível (delete de repo/branch/secret/membro), isso deve estar claro na descrição da tool.
- **Determinismo**: mesma operação + mesmo estado → mesma classificação de risco.
- **Portabilidade de LLM**: documentação suficiente para qualquer LLM autorizada operar sem depender de memória de conversa anterior.

## 5. Contrato de `config/repos.yaml`

~~~yaml
repos:
  nome-do-repositorio:
    criticality: critical | high | medium | low
    description: "..."
    default_branch: main
    notes:
      - "..."
~~~

## 6. Critérios de aceite do MCP

1. `gh_whoami` retorna App e lista de repositórios visíveis à instalação — primeiro teste real de integração;
2. `initialize` e `tools/list` funcionam via protocolo MCP real (local e, quando publicado, via HTTPS);
3. uma tool READ real retorna dado correto (ex.: `gh_list_repos` bate com o que se vê na UI do GitHub);
4. uma tool CRITICAL real, com confirmação, executa e o efeito é validado por uma leitura subsequente;
5. `gh_delete_repo` sem confirmação é recusado; com `CONFIRMO` (errado) é recusado; só com `CONFIRMO_DESTRUTIVO` executa;
6. `gh_set_actions_secret` não deixa o valor em texto claro em nenhum log/retorno;
7. auth pública (X-API-Key) funciona quando publicado;
8. break-glass permanece off por padrão.

## 7. Definition of Done

Qualquer feature deste MCP só está concluída quando: implementada, classificada por risco, auditada, testada (pelo menos localmente; idealmente também contra a API real), documentada, sem segredo no Git, e incorporada ao RAG/Instructions se alterar comportamento.
