# 05 — RUNBOOK COPY/PASTE — Setup, Deploy e Recuperação

Versão: 2026-09-19
Status: canônico
Objetivo: permitir reconstrução operacional por uma LLM ou humano autorizado, do zero (GitHub App ainda não existe) até homologado.

IMPORTANTE: comandos abaixo não contêm segredos; alguns passos geram/exibem segredos na tela do GitHub — nunca cole esse conteúdo em chat, issue ou Git.

---

# PARTE A — CRIAR O GITHUB APP (passo humano, obrigatório antes de tudo)

## A1. Criar o App

GitHub → organização `verticalpartsIA` → Settings → Developer settings → GitHub Apps → New GitHub App.

Campos importantes:
- **GitHub App name**: `VerticalParts GitHub MCP` (ou similar, precisa ser único no GitHub);
- **Homepage URL**: `https://github.com/verticalpartsIA/verticalparts-github-mcp`;
- **Webhook**: desmarcar "Active" por enquanto (este MCP não usa webhooks na v1);
- **Permissions** (Repository permissions — conceder só o necessário para o escopo combinado):
  - Contents: Read and write (arquivos, branches)
  - Metadata: Read-only (obrigatório, sempre marcado)
  - Issues: Read and write
  - Discussions: Read and write
  - Pull requests: Read and write
  - Actions: Read and write (workflows)
  - Secrets: Read and write (Actions secrets)
  - Variables: Read and write (Actions variables)
  - Administration: Read and write (criar/apagar repositório, branch protection) — **permissão mais sensível, avalie se realmente precisa em todos os repositórios**
- **Permissions** (Organization permissions):
  - Members: Read and write (convidar/remover membro, mudar papel)
- **Where can this GitHub App be installed?**: "Only on this account" (a org `verticalpartsIA`).

## A2. Gerar a chave privada

Na página do App recém-criado → "Private keys" → "Generate a private key". Baixa um arquivo `.pem`. **Esse arquivo só pode ser baixado uma vez por geração** — guarde-o já no local final.

## A3. Anotar o App ID

Aparece no topo da página do App ("App ID: NNNNN").

## A4. Instalar o App na organização

Na página do App → "Install App" → escolher `verticalpartsIA` → "All repositories" ou "Only select repositories" (recomendado começar por "Only select repositories" com os repositórios que realmente precisam de administração agora, e ampliar depois).

## A5. Anotar o Installation ID

Depois de instalar, a URL da página de configuração da instalação tem o formato `github.com/organizations/verticalpartsIA/settings/installations/NNNNNN` — o número final é o Installation ID. Alternativa: `GET /orgs/verticalpartsIA/installations` autenticado como App (ou perguntar ao operador humano, que vê na UI).

---

# PARTE B — CONFIGURAR O AMBIENTE

## B1. Levar a chave privada para o host de execução

~~~bash
sudo mkdir -p /opt/verticalparts-github-mcp/secrets
sudo chmod 700 /opt/verticalparts-github-mcp/secrets
# copiar o .pem baixado no passo A2 para:
# /opt/verticalparts-github-mcp/secrets/github-app-private-key.pem
sudo chmod 600 /opt/verticalparts-github-mcp/secrets/github-app-private-key.pem
~~~

## B2. Preencher `.env`

~~~bash
cp .env.example .env
~~~

Preencher `GITHUB_APP_ID`, `GITHUB_APP_INSTALLATION_ID`, `GITHUB_APP_PRIVATE_KEY_PATH` com os valores das PARTES A2/A3/A5.

## B3. Preencher `config/repos.yaml`

~~~bash
cp config/repos.example.yaml config/repos.yaml
~~~

Editar com os repositórios reais e a criticidade de cada um (ver `02_SPEC` seção 5).

## B4. Instalar dependências

~~~bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e .
~~~

---

# PARTE C — PRIMEIRO TESTE REAL (local, stdio)

## C1. Rodar localmente

~~~bash
MCP_TRANSPORT=stdio verticalparts-github-mcp
~~~

(ou configurar um cliente MCP local — Claude Desktop/Claude Code — apontando para o binário, para testar via tools/call de verdade)

## C2. Primeiro teste de integração real

Chamar `gh_whoami`. Esperado: retorna `app.id` batendo com o App ID configurado, e uma lista de repositórios que a instalação enxerga (batendo com o que foi escolhido no passo A4).

Se falhar: revisar App ID, Installation ID, path/permissão da chave privada, e se a instalação (passo A4) realmente foi concluída.

## C3. Segundo teste: uma leitura real

`gh_list_repos()` — deve bater com os repositórios visíveis à instalação.

## C4. Terceiro teste: uma tool crítica real, em repositório de teste

Criar uma issue de teste (`gh_create_issue`) em um repositório não-crítico, com `confirmation="CONFIRMO"`. Validar na UI do GitHub que a issue apareceu. Depois, se quiser, fechar/limpar manualmente.

Só depois desses 3 testes reais este MCP pode ser considerado "homologado" — atualizar `00_READ_FIRST` e `README.md` com a evidência.

---

# PARTE D — DEPLOY EM PRODUÇÃO (mesmo padrão do infra-mcp)

## D1. Clonar no host

~~~bash
git clone https://github.com/verticalpartsIA/verticalparts-github-mcp.git /opt/verticalparts-github-mcp
cd /opt/verticalparts-github-mcp
python3 -m venv .venv
.venv/bin/pip install -e .
~~~

## D2. Usuário dedicado

~~~bash
sudo useradd --system --home /opt/verticalparts-github-mcp --shell /usr/sbin/nologin github-mcp
sudo chown -R github-mcp:github-mcp /opt/verticalparts-github-mcp
~~~

Avaliar se esse usuário precisa de sudo para alguma operação (diferente do infra-mcp, este MCP não opera SSH/Docker/systemd de outro host — em princípio não precisa de sudo nenhum, só executa chamadas HTTP para `api.github.com`).

## D3. Instalar o systemd unit

~~~bash
sudo cp systemd/verticalparts-github-mcp.service.example /etc/systemd/system/verticalparts-github-mcp.service
# editar paths se necessário
sudo systemctl daemon-reload
sudo systemctl enable --now verticalparts-github-mcp.service
sudo systemctl is-active verticalparts-github-mcp.service
~~~

## D4. Nginx + TLS

~~~bash
sudo cp nginx/github-mcp.vpsistema.com.example.conf /etc/nginx/sites-available/github-mcp.vpsistema.com
# gerar uma X-API-Key forte:
openssl rand -hex 32
# substituir SUBSTITUA_PELA_CHAVE_REAL_NUNCA_COMMITAR no arquivo pelo valor gerado
# salvar o valor real em /root/github-mcp-auth-token (600, root:root) no host, fora do Git
sudo ln -s /etc/nginx/sites-available/github-mcp.vpsistema.com /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl reload nginx
certbot --nginx -d github-mcp.vpsistema.com
~~~

## D5. Validar endpoint público

~~~bash
curl -i https://github-mcp.vpsistema.com/mcp
# esperado: 401 sem X-API-Key
~~~

## D6. Conectar no Claude

Nome: `VerticalParts GitHub`
URL: `https://github-mcp.vpsistema.com/mcp`
Autenticação: Sem login
Header: `X-API-Key`

---

# PARTE E — ATUALIZAR O PRÓPRIO GITHUB MCP

Mesmo padrão do `verticalparts-infrastructure-mcp` PARTE G — se `/opt/verticalparts-github-mcp` acabar sendo `root:root`, as mesmas ressalvas de ownership do Git se aplicam (`git config --global --add safe.directory`, usar `sudo`/break-glass equivalente se as tools estruturadas desse próprio MCP não tiverem privilégio de escrita ali). Ver `verticalparts-infrastructure-mcp/05_RUNBOOK` PARTE G para o procedimento de referência completo.

Passos:
1. `sudo git -C /opt/verticalparts-github-mcp pull --ff-only`;
2. `sudo /opt/verticalparts-github-mcp/.venv/bin/pip install -e /opt/verticalparts-github-mcp` (se `pyproject.toml` mudou);
3. `sudo /opt/verticalparts-github-mcp/.venv/bin/python3 -m py_compile src/verticalparts_github_mcp/*.py`;
4. `sudo systemctl restart verticalparts-github-mcp.service`;
5. `sudo systemctl is-active verticalparts-github-mcp.service`;
6. validar `tools/list` e uma tool de leitura real.

---

# PARTE F — ROTACIONAR A CHAVE PRIVADA DO GITHUB APP

1. Na página do App → "Private keys" → "Generate a private key" (gera uma nova, sem invalidar a antiga ainda);
2. copiar a nova chave para o host, path novo ou sobrescrevendo (com backup da antiga);
3. reiniciar o serviço;
4. validar com `gh_whoami`;
5. só depois de confirmar que a nova chave funciona, voltar na página do App e revogar a chave antiga.

---

# PARTE G — ROTACIONAR A X-API-KEY DO GATEWAY

Mesmo procedimento do `verticalparts-infrastructure-mcp/05_RUNBOOK` PARTE Y.

---

# PARTE H — INCIDENTE: `gh_whoami` FALHA COM 401

1. conferir se `GITHUB_APP_ID` e `GITHUB_APP_INSTALLATION_ID` no `.env` batem com os anotados nos passos A3/A5;
2. conferir se o arquivo da chave privada existe no path configurado e tem conteúdo válido (começa com `-----BEGIN RSA PRIVATE KEY-----` ou `-----BEGIN PRIVATE KEY-----`);
3. conferir se a chave não foi revogada na página do App;
4. conferir se a instalação (passo A4) ainda existe e não foi removida/suspensa;
5. só depois de eliminar essas hipóteses, investigar o código.

---

# PARTE I — CRITÉRIO DE SUCESSO

Nunca declare "pronto" só porque um comando rodou. Para este MCP:
- `gh_whoami` funciona e mostra a instalação certa;
- `tools/list` retorna as 38 tools;
- uma tool READ real bate com o que se vê na UI do GitHub;
- uma tool CRITICAL real, com confirmação, executa e o efeito é validado por leitura;
- auth pública funciona (quando publicado);
- nenhum segredo apareceu em nenhuma resposta.
