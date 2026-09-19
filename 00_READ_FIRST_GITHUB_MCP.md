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

Este projeto está na fase de **scaffold completo, ainda não homologado contra a API real**:

- código: 38 tools implementadas, com validação de input e classificação de risco (`READ`/`CRITICAL`/`DESTRUCTIVE`/`BREAK_GLASS`), seguindo exatamente o mesmo padrão do `verticalparts-infrastructure-mcp` (`safety.py`, `audit.py` são praticamente idênticos, adaptados);
- testado localmente sem GitHub App real: compilação, import real do módulo + registro das 38 tools no FastMCP sem duplicidade, gating de confirmação exercitado (bloqueio correto de `gh_delete_repo` sem confirmação, exigência de `CONFIRMO_DESTRUTIVO` em vez de `CONFIRMO`, bloqueio de remoção de branch `main`, bloqueio de leitura/escrita de arquivo com nome tipicamente secreto, bloqueio de break-glass com a flag desligada), geração e verificação de JWT RS256 com uma chave RSA gerada localmente (mesmo algoritmo/formato que o GitHub App usa de verdade), round-trip completo de criptografia sealed-box (libsodium/NaCl) idêntico ao que a API de secrets do Actions exige;
- **não testado ainda**: nenhuma chamada real contra `api.github.com`, porque o GitHub App da organização ainda não existe. Isso é o próximo passo, não uma pendência técnica — é literalmente a próxima ação humana necessária (ver seção 5).
- não deployado em nenhum host ainda.

Interpretação obrigatória para LLM: não declare este MCP "homologado" ou "em produção" até que exista evidência real de chamada bem-sucedida contra `api.github.com` com o GitHub App de verdade, seguida de deploy e teste do endpoint público. Testes locais com chaves/organizações fictícias provam que o **código** está correto; não provam que a **integração real** funciona.

## 5. Próximos passos para sair do scaffold

1. Criar o GitHub App na organização `verticalpartsIA` (Settings → Developer settings → GitHub Apps) com as permissões descritas em `05_RUNBOOK` PARTE A;
2. Gerar e guardar a chave privada (`.pem`) fora do Git;
3. Instalar o App nos repositórios desejados (ou em todos);
4. Preencher `.env` real (App ID, installation ID, caminho da chave);
5. Rodar localmente e testar `gh_whoami` — primeiro teste real de integração;
6. Deploy em host (systemd + Nginx + X-API-Key, mesmo padrão do infra-mcp) — ver `05_RUNBOOK` PARTE B em diante;
7. Homologar: `initialize`, `tools/list`, uma tool de leitura real, uma tool crítica com confirmação real;
8. Só então atualizar este documento e o `README.md` para "homologado", com evidência.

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
