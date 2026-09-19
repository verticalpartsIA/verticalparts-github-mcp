# 00 — LEIA PRIMEIRO — VerticalParts GitHub MCP

Versão documental: 2026-09-19
Status: canônico
Escopo: administração do GitHub da organização `verticalpartsIA` por LLM

## 1. Finalidade deste conjunto

Este repositório contém o MCP de administração do GitHub da VerticalParts. Ele existe para permitir que uma LLM opere repositórios, issues, pull requests, Actions (workflows/secrets/variáveis) e membros da organização com confirmação proporcional ao risco, sem depender de memória humana sobre nomes de repositório, branches ou comandos de API.

Irmão deste projeto: `verticalpartsIA/verticalparts-infrastructure-mcp` (VPS + Hostinger). Mesma filosofia, aplicada a um domínio diferente. Se algo aqui parecer incompleto, o repositório de infraestrutura (já homologado em produção) é a referência de como esse padrão amadurece com o tempo.

## 2. Ordem obrigatória de leitura para LLMs

1. `00_READ_FIRST_GITHUB_MCP.md` — mapa e precedência.
2. `03_INSTRUCTIONS_LLM_GITHUB_MCP_VERTICALPARTS.md` — regras de comportamento.
3. `01_RAG_GITHUB_MCP_VERTICALPARTS.md` — conhecimento operacional e roteamento.
4. `02_SPEC_GITHUB_MCP_VERTICALPARTS.md` — requisitos e contratos.
5. `04_SDD_GITHUB_MCP_VERTICALPARTS.md` — desenho técnico.
6. `05_RUNBOOK_COPY_PASTE_SETUP_AND_RECOVERY.md` — execução, setup do GitHub App e recuperação.
7. `README.md`, `config/*.example.yaml` e código-fonte para detalhes complementares.

## 3. Hierarquia de verdade

1. Estado vivo observado por leitura segura da API do GitHub (`gh_list_repos`, `gh_get_repo`, `gh_list_branches`, etc.).
2. `config/repos.yaml` do ambiente de execução — registro de criticidade/contexto por repositório, **não** um cache de estado.
3. Código em `src/verticalparts_github_mcp/`.
4. Documentos canônicos numerados na raiz.
5. Memória de conversa ou suposição humana.

Nunca invente nome de repositório, branch, usuário, número de issue/PR, workflow ou secret. Descubra por leitura antes de mutar.

## 4. Estado atual conhecido em 2026-09-19

Este projeto está **homologado end-to-end contra a API real do GitHub**, rodando localmente (stdio) em `/opt/verticalparts-github-mcp` na VPS. Ainda não publicado como endpoint HTTP (falta PARTE D do runbook).

Correção importante de topologia: `verticalpartsIA` é uma **conta de usuário pessoal do GitHub, não uma organização**. O GitHub App foi criado e instalado em `@verticalpartsIA` (App ID `5003128`, instalado com "All repositories" — 35 repositórios visíveis em 2026-09-19). Isso significa que os endpoints de **organização** (`gh_list_org_members`, `gh_invite_org_member`, `gh_remove_org_member`, `gh_set_org_membership`/permissão de membro) **não se aplicam** hoje — GitHub retorna 404 para esses endpoints quando o alvo não é uma org. As tools continuam no código (não são bug, só ficam inertes até a conta eventualmente virar organização, se algum dia isso acontecer) — ver `01_RAG` seção RAG-003A para o detalhe.

Evidência de homologação (2026-09-19, contra `api.github.com` real, App ID `5003128`, installation `163064449`):
- **Teste 1 (auth)**: `gh_whoami` equivalente → `GET /app` autenticado com o JWT do App retornou `200` com `id=5003128`, `slug=verticalparts-github-mcp`, `owner=verticalpartsIA`.
- **Teste 2 (leitura)**: `GET /installation/repositories` retornou os 35 repositórios instalados, batendo com a UI do GitHub.
- **Teste 3 (escrita real + validação)**: `gh_create_issue` equivalente criou a issue [#1](https://github.com/verticalpartsIA/verticalparts-github-mcp/issues/1) em `verticalparts-github-mcp`, lida de volta por número (`GET /issues/1`) confirmando os dados, depois fechada (`state=closed`, `state_reason=not_planned`) como limpeza do próprio teste — ciclo completo criar → validar → reverter.
- **Bug real encontrado e corrigido durante o teste 1**: `get_app()` inicialmente autenticava `GET /app` com o installation token em vez do JWT do App — GitHub respondia `401 "A JSON web token could not be decoded"` (installation token não tem formato de JWT). `GET /app` é o único endpoint da API que exige autenticação como o App em si; corrigido em `github_client.py` (commit `05d805c`) para usar o JWT diretamente nesse caso específico, sem passar pelo fluxo normal de installation token.

**Deploy público concluído e homologado (2026-09-19)**: `https://github-mcp.vpsistema.com/mcp` está no ar, atrás de Nginx + TLS (Let's Encrypt, expira 2026-12-18) + `X-API-Key`, servido pelo `verticalparts-github-mcp.service` (systemd, usuário `github-mcp`, bind `127.0.0.1:8021`).

**Bug adicional encontrado e corrigido após o deploy (2026-09-19)**: ao testar `gh_list_repos` de verdade pelo protocolo MCP (não só pelo script de homologação), o endpoint `GET /orgs/{org}/repos` retornou `404` — mesma causa raiz do parágrafo acima (conta pessoal, não org). Primeira tentativa de correção trocou para `GET /users/{login}/repos`, mas isso se mostrou **pior**: esse endpoint só devolve repositórios **públicos** com um installation token, escondendo silenciosamente todos os privados (14 de 35, faltando justamente os de produção como `005_vpclick`/`003_requisicoes`). Correção final (commit `3121f0d`): `list_org_repos` cai para `GET /installation/repositories` (o mesmo endpoint que `gh_whoami` já usa) filtrado por dono, que devolve os 35 repositórios corretos (21 privados + 14 públicos). Lição registrada: perda silenciosa de dado é pior que erro visível — sempre preferir o endpoint que já foi provado retornar o conjunto completo.

Evidência de homologação do protocolo MCP em si (via HTTPS público, requisições reais):
- sem `X-API-Key`: `401` ✓
- com `X-API-Key` errada: `401` ✓
- `initialize` com a chave correta: `200`, `serverInfo.name="VerticalParts GitHub"`, `protocolVersion="2024-11-05"` ✓
- `tools/list`: **38 tools**, sem duplicidade, batendo exatamente com o catálogo do README ✓

Isso fecha todos os critérios de aceite da PARTE I do runbook.

**Homologação funcional ampliada (2026-09-19)** — depois do deploy, testes reais adicionais via `tools/call` no protocolo MCP público, todos contra `verticalparts-github-mcp` (repositório próprio do MCP, baixo blast radius), com limpeza completa ao final de cada um:
- `gh_list_repos` (após o fix da nota acima): 35 repositórios corretos, 21 privados + 14 públicos ✓
- `gh_create_branch` → `gh_commit_file` → `gh_create_pull_request` → `gh_comment_issue` → `gh_get_pull_request`: ciclo completo de PR real (branch criada, arquivo commitado e assinado/verificado via GPG, PR [#2](https://github.com/verticalpartsIA/verticalparts-github-mcp/pull/2) criado, comentado, lido de volta com `mergeable_state=clean`), depois fechado sem merge e branch apagada — nenhum resíduo no repositório ✓
- `gh_create_issue` → leitura → fechamento (issue [#1](https://github.com/verticalpartsIA/verticalparts-github-mcp/issues/1)) ✓

**Status final: homologação encerrada.** Este MCP está em produção, com autenticação, leitura, escrita crítica (branch/arquivo/PR/comentário/issue) e o próprio protocolo MCP público todos validados contra a API real do GitHub, não apenas testados localmente. Dois bugs reais foram encontrados e corrigidos no processo (`get_app` usando credencial errada; `gh_list_repos` quebrado para conta pessoal, com um near-miss de perda silenciosa de repositórios privados na primeira tentativa de correção) — ambos documentados com a causa raiz e a lição, não só o patch.

## 5. Próximos passos (não-bloqueantes)

Tudo que era pré-requisito para produção está feito. Itens que ficam para depois, por decisão consciente, não por pendência técnica:
- Conectar este endpoint num cliente MCP real (Claude) e validar por ali — os testes até aqui foram via `curl` direto no protocolo, nunca através de um cliente MCP de fato.
- Rotacionar a chave privada do App periodicamente (ver `05_RUNBOOK` PARTE F) — sem prazo definido ainda.
- Se um dia `verticalpartsIA` virar organização de verdade, revisitar RAG-003A e as tools de "membro" que hoje ficam inertes.

## 6. MCPs relacionados

Infrastructure MCP (VPS + Hostinger):
`https://infra-mcp.vpsistema.com/mcp`

GitHub MCP (este projeto, quando homologado):
`https://github-mcp.vpsistema.com/mcp` (planejado)

Conector GitHub genérico (já em uso hoje via Claude Code, sem modelo de confirmação por risco): não é substituído por este projeto para uso interativo casual — este MCP existe para dar governança às operações que merecem confirmação explícita e auditoria, especialmente as destrutivas.

## 7. Segredos

Nunca versionar nem reproduzir:
- chave privada do GitHub App (`.pem`);
- `X-API-Key` do gateway deste MCP;
- valor de qualquer secret do Actions.

É permitido documentar o local seguro de recuperação do segredo e o comando para lê-lo no host autorizado, seguindo exatamente a mesma convenção do `verticalparts-infrastructure-mcp`.

## 8. Confirmações de risco

- leitura: sem confirmação;
- crítico/reversível: `CONFIRMO`;
- destrutivo: `CONFIRMO_DESTRUTIVO`;
- shell/API arbitrária: `BREAK_GLASS` e `GITHUB_ALLOW_BREAK_GLASS=true`.

Break-glass deve permanecer desligado normalmente.

## 9. Regra final

Uma LLM que leia os arquivos canônicos deve conseguir: entender a arquitetura, descobrir o estado real via API, recuperar o conector, criar/proteger um repositório, gerenciar um pull request, administrar secrets/variáveis de Actions com segurança, administrar membros da organização, e saber quando parar e pedir confirmação — sem nunca expor um segredo.
