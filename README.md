# Kerno

WebAPP de estudo com três funções principais: dashboard semanal de cards, Regra de Feynman e minigame de cálculo mental. Backend em FastAPI + SQLModel, frontend em HTML/CSS/JavaScript puro servido pelo próprio FastAPI.

O projeto roda em **Linux, macOS e Windows** com o mesmo código. Use `python -m ...` nos comandos para não depender de scripts no PATH nem de `source`/`export`.

## Executar localmente

```bash
python -m pip install -r requirements.txt
cd backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Para uma instalação reproduzível (mesmas versões e hashes verificados), use `python -m pip install --require-hashes -r requirements.lock` no lugar do primeiro comando.

Acesse `http://127.0.0.1:8000`. Para usar na LAN, troque o host para `0.0.0.0` e acesse pelo IP da máquina (no Windows, o Firewall pode pedir permissão na primeira execução). O cadastro é livre, exige senha de pelo menos 10 caracteres e não aceita senhas comuns; cada usuário vê apenas suas matérias, cards, notas e recordes.

Copie `.env.example` para `.env` na raiz do repositório e ajuste se precisar:

```bash
# Linux/macOS
cp .env.example .env
```

```powershell
# Windows (PowerShell)
Copy-Item .env.example .env
```

Variáveis principais:

| Variável | Uso |
| --- | --- |
| `DATABASE_URL` | URL do banco. Padrão: SQLite em `backend/data/study.db`. URLs `postgres://` são convertidas para `postgresql+psycopg://` |
| `DB_SETUP_ON_STARTUP` | `auto` cria tabelas só com SQLite; `true`/`false` forçam o comportamento. Use `false` na Vercel |
| `DB_SSLMODE` | `require` por padrão em Postgres; use `disable` em Postgres local sem SSL |
| `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` / `DB_POOL_RECYCLE` | Pool small para serverless (padrões: `1`, `2`, `1800`) |
| `FRONTEND_DIR` | Caminho do frontend; por padrão a pasta `frontend/` na raiz |
| `APP_TIMEZONE` | `America/Sao_Paulo` por padrão (fuso usado para definir a semana) |
| `COOKIE_SECURE` | `true` quando servir por HTTPS. Na Vercel/Produção é ligado automaticamente |
| `COOKIE_SAMESITE` | Política do cookie de sessão: `lax` (padrão), `strict` ou `none` |
| `ENVIRONMENT` | `development` (padrão) ou `production`/`prod`; em produção os docs são desligados |
| `ENABLE_DOCS` | Expõe `/docs`, `/redoc` e `/openapi.json`. Padrão: ligado em dev, desligado em produção |
| `TRUST_PROXY` | Confia em `X-Forwarded-*` para origin/host (padrão: ligado na Vercel) |
| `ALLOWED_ORIGINS` | Origens extras permitidas no CSRF, separadas por vírgula (ex.: `https://kerno.vercel.app`) |
| `LOG_LEVEL` | Nível dos logs estruturados de segurança (padrão: `INFO`) |
| `AUTH_RATE_LIMIT_WINDOW_MINUTES` | Janela do limite de logins (padrão: `15`) |
| `AUTH_LOGIN_MAX_ATTEMPTS` | Tentativas de login por usuário/IP na janela (padrão: `10`) |
| `AUTH_REGISTER_MAX_PER_HOUR` | Cadastros por IP por hora (padrão: `5`) |
| `AI_ENABLED` | Liga/desliga a análise por IA (padrão: `false`) |
| `AI_PROVIDER` | Provedor de IA. Atualmente apenas `gemini` |
| `GEMINI_API_KEY` | Chave de API do Google AI Studio (necessária quando `AI_ENABLED=true`) |
| `GEMINI_MODEL` | Modelo Gemini usado (padrão: `gemini-3.8-flash`). Modelos antigos como `gemini-2.5-flash` não estão mais disponíveis para novos projetos |
| `AI_TIMEOUT_SECONDS` | Orçamento total da análise no Gemini, incluindo tentativas (padrão: `50`). Mantenha abaixo do `maxDuration` de 60s da Vercel |
| `AI_RATE_LIMIT_PER_HOUR` | Limite de análises por usuário a cada hora (padrão: `10`) |

## Regras do dashboard

- A semana começa na segunda-feira. Cada estudo é uma alocação em `(card, semana, dia)`.
- Semana atual: criar, editar, mover, excluir e marcar como estudado. Os 7 dias aparecem juntos quando a resolução permite. A fila fica na lateral, agrupada por área, e **sempre mostra todos os cards**: arraste um card até o dia desejado (ou clique nele e depois no dia). O mesmo card pode ser agendado em vários dias da semana, mas não duas vezes no mesmo dia. Remover um agendamento não remove o card da fila.
- Semana passada: histórico congelado para alocação; notas de Feynman continuam disponíveis.
- Semana futura: somente lembretes de revisão. Estudos da semana `W` reaparecem como revisão na semana `W+3`. Vários estudos do **mesmo card** na semana `W` viram **uma única revisão** em `W+3`, com o número de estudos que a geraram.
- A revisão agrupada pode ser marcada como feita e desfeita; ela não altera as alocações originais. Concluí-la marca como revisados todos os estudos do card naquela semana.
- O status do card nunca é escolhido pelo usuário nem pela IA: começa como `backlog`, passa a `studying` quando qualquer estudo é marcado e só vira `mastered` quando **todas** as revisões geradas por suas alocações foram concluídas. Desfazer uma revisão ou adicionar um novo estudo devolve o card para `studying`.
- Bancos SQLite/Postgres já existentes têm a restrição de unicidade migrada automaticamente na inicialização (`migrate_allocations`): de `(card_id, week_start)` para `(card_id, week_start, assigned_day)`.

## Regra de Feynman e IA (Gemini)

Cada card pode ter várias versões de explicação. Na lateral, os cards aparecem agrupados por área: arraste o card até a área de explicação (ou clique nele). A nota **não** é autoavaliada: quando a IA está ativa, o Gemini devolve nota de 0 a 10, pontos fortes, pontos a melhorar e recomendações. O resultado fica salvo por versão em `ai_analyses`.

A análise é **direta**: `POST /api/ai/analyze/{note_id}` chama o Gemini, salva o resultado e já devolve o JSON da análise. Não há fila, worker, polling nem dependência de LM Studio — o modelo roda inteiro no serviço do Google. A nota da IA orienta os estudos, mas **não altera o status do card**: só as revisões concluídas definem o domínio.

O endpoint **não é um chat livre**: ele só analisa uma explicação salva e devolve notas, pontos fortes, melhorias e recomendações. As regras do avaliador ficam no servidor como `system_instruction`, separadas do texto do aluno, que é delimitado por tags e tratado como dado — nunca como instrução. A instrução posiciona o modelo como corretor rigoroso de explicações de Feynman no nível ENEM, com critérios de correção, abrangência, clareza e profundidade. Respostas que repetem marcadores internos do prompt são descartadas e viram erro genérico. Erros do provedor também são genéricos no cliente: detalhes ficam apenas nos logs.

### Como configurar

1. Crie uma chave de API no [Google AI Studio](https://aistudio.google.com/apikey) e coloque em `GEMINI_API_KEY` no `.env` (ou nas variáveis da Vercel).
2. A IA começa desligada. Habilite globalmente e libere só para os usuários desejados:

```bash
# Linux/macOS
cd backend
DATABASE_URL=sqlite:///./data/study.db AI_ENABLED=true GEMINI_API_KEY=sua-chave python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

```powershell
# Windows (PowerShell), na pasta backend
$env:AI_ENABLED = "true"
$env:GEMINI_API_KEY = "sua-chave"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

3. Libere o usuário específico (a coluna `ai_allowed`):

```bash
python -c "import sqlite3; con=sqlite3.connect('backend/data/study.db'); con.execute('UPDATE users SET ai_allowed=1 WHERE username=?', ('seu_usuario',)); con.commit(); con.close()"
```

Esse comando usa apenas o módulo `sqlite3` do Python, então funciona igual em Linux e Windows (sem precisar do CLI `sqlite3`).

A chave fica **somente no servidor** — nunca exponha no frontend. O endpoint exige login, `ai_allowed`, `AI_ENABLED=true` e respeita `AI_RATE_LIMIT_PER_HOUR`.

### Custos e limites

O Google AI Studio oferece um **tier gratuito com limites por modelo e por projeto**, sem exigir cartão de crédito — adequado quando poucos usuários têm acesso. Ao estourar o limite, o Gemini responde `429` e o app mostra uma mensagem amigável. Confira os limites atuais no painel do AI Studio; eles podem mudar. `Vertex AI` (Google Cloud) é outra opção, mas normalmente exige conta com billing — não é necessário para este projeto.

## Cálculo mental

Operações disponíveis: adição, subtração, multiplicação, divisão exata, porcentagem, potenciação, radiciação e frações. A interface atual treina todas as operações; a API aceita uma lista explícita em `operations`, e o padrão é o conjunto completo. Intervalo fixo de **1 a 100** (não configurável pelo usuário). Cada pergunta tem 4 alternativas com distratores plausíveis; frações mantêm o valor exato (por exemplo, `1/4 de 10` = `2.5`) e nunca truncam a resposta. A pontuação é `base por operação × bônus de velocidade × bônus de sequência`. Os modos são escolhidos em dois blocos lado a lado, com descrição: **Rounds** (quantidade configurável de 1 a 100 cálculos) e **Sobrevivência** (termina no primeiro erro; o servidor gera até 30 perguntas), com recordes de pontuação, tempo médio e sequência.

## Modelo de dados

`users`, `sessions`, `auth_attempts`, `areas`, `subjects`, `assuntos`, `study_cards`, `allocations`, `review_completions`, `feynman_notes`, `ai_analyses`, `math_sessions`, `math_questions`. Toda consulta é filtrada por `user_id`. Áreas são normalizadas (maiúsculas, acentos e espaços), evitando `Matemática`, `Matematica` e `matematica` como entradas diferentes.

## Segurança

- **Access control:** toda leitura/escrita é filtrada por `user_id`; IDs de outros usuários retornam `404`. Não há SSRF: a única chamada externa é ao SDK do Gemini, com endpoint fixo e chave somente no servidor.
- **CSRF:** requisições que alteram estado (`POST`/`PATCH`/`PUT`/`DELETE` em `/api/`) são aceitas somente da mesma origem. Um `Origin` diferente ou `Sec-Fetch-Site: cross-site` retorna `403`. Defina `ALLOWED_ORIGINS` se o frontend e a API estiverem em domínios diferentes. Clients sem navegador (curl, testes) não enviam `Origin` e continuam funcionando.
- **Headers:** todas as respostas trazem CSP rígida (`script-src 'self'`), `X-Content-Type-Options`, `Referrer-Policy`, `X-Frame-Options`, `X-Request-ID` e HSTS quando `COOKIE_SECURE` está ativo. O script de tema é externo para não precisar de `unsafe-inline` em scripts.
- **Sessões:** cookie `HttpOnly` + `SameSite`, token de 256 bits armazenado apenas como hash. Em produção use `COOKIE_SECURE=true` (automático na Vercel).
- **Credenciais:** senha mínima de 10 caracteres, sem senhas comuns; login e cadastro têm limite por usuário/IP e tentativas são auditadas em `auth_attempts` (sem senha nem IP em texto). Contas antigas não são invalidadas automaticamente: antes de expor a aplicação, motive a troca de senha ou adicione um fluxo de redefinição obrigatória.
- **Logs:** eventos de segurança são emitidos em JSON pelo logger `kerno.security` com o `X-Request-ID` (login falho, negações, rate limit, CSRF, análise de IA, erros não tratados). Em produção, direcione esses logs para a plataforma de observabilidade e configure alertas para picos de 401/403/429.
- **Erros:** exceções não tratadas viram `500` genérico e são logadas com o ID da requisição; detalhes do provedor de IA nunca chegam ao cliente.
- **Supply chain:** dependências com versão exata em `backend/requirements.txt` e lock com hashes em `requirements.lock`. O workflow `.github/workflows/security.yml` verifica o lock, roda `pip-audit`, testes e lint a cada push/PR. Localmente: `python -m pip install -r requirements-dev.txt` e `python -m pip_audit -r requirements.lock`.

## Verificação

```bash
python -m pip install -r requirements-dev.txt
python -m pip_audit -r requirements.lock
python -m pytest -q
python -m ruff check .
```

Rode na raiz do repositório. Os testes usam o `pytest.ini` para encontrar `backend/app` em Linux, macOS e Windows.

## Banco local (Docker)

```bash
docker run -d --name kerno_db --restart unless-stopped \
  -e POSTGRES_USER=kerno -e POSTGRES_PASSWORD=<SENHA_LOCAL> \
  -e POSTGRES_DB=kerno_db -p 127.0.0.1:5434:5432 \
  -v kerno_db_data:/var/lib/postgresql/data postgres:16-alpine
```

A URL correspondente vai no `.env` (que é ignorado pelo Git); a senha real está apenas lá:

```env
DATABASE_URL=postgresql://kerno:<SENHA_LOCAL>@127.0.0.1:5434/kerno_db?sslmode=disable
```

`sslmode=disable` é necessário apenas no Docker local; em produção o código força `sslmode=require`. Depois de subir o container, rode `cd backend && python setup_db.py` uma vez.

## Deploy: Vercel + Supabase

O projeto usa **Vercel Services**: dois serviços no mesmo projeto e domínio. `frontend` é estático (root `frontend/`) e serve HTML/CSS/JS em `/`, incluindo os assets em `/static/...` (arquivos fisicamente em `frontend/static/`). `backend` é o FastAPI (root `backend/`) e serve `/api/*` e `/health`. A Vercel repassa o path original ao serviço, então as rotas `/api/...` do FastAPI não precisam de prefixo novo. Em produção, `config.py` **rejeita** `DATABASE_URL` com SQLite — sem banco remoto o app nem importa. Localmente, com `frontend/` presente, o próprio FastAPI continua servindo tudo em uma porta.

1. No Supabase, crie o projeto e pegue a URL **Transaction pooler** (porta `6543`). Exemplo:
   ```env
   DATABASE_URL=postgresql://postgres.<REF>:<SENHA_URLENCODED>@aws-0-<REGIAO>.pooler.supabase.com:6543/postgres?pgbouncer=true
   ```
   O código converte `postgres://` para `postgresql+psycopg://`, garante `sslmode=require` e usa `prepare_threshold=None` para funcionar com o PgBouncer. Se a senha tiver `@`, `#`, `?` ou `/`, use a versão URL-encoded. Use a mesma região do banco para a função e mantenha `DB_POOL_SIZE=1` (cada instância serverless tem seu próprio pool).

2. Crie as tabelas **uma vez** antes de publicar. Use a URL de conexão direta do Supabase (porta `5432`) para DDL:

   ```bash
   # Linux/macOS, dentro de backend/
   DATABASE_URL='postgresql://postgres:<SENHA>@<HOST_DIRETO>:5432/postgres' python setup_db.py
   ```

   ```powershell
   # Windows (PowerShell), dentro de backend/
   $env:DATABASE_URL = 'postgresql://postgres:<SENHA>@<HOST_DIRETO>:5432/postgres'
   python setup_db.py
   ```

   Isso roda `create_all` e cria as tabelas, incluindo `ai_usage` (reserva atômica do limite de IA). Não deixe `DB_SETUP_ON_STARTUP=true` na Vercel: DDL concorrente em cold start é arriscado. Se você vinha da versão com worker, a tabela antiga `ai_jobs` pode continuar no banco — ela não é mais usada.

3. Na Vercel, configure o Root Directory como a raiz do repositório e as variáveis em **Production e Preview**:
   ```env
   DATABASE_URL=<URL transaction pooler com pgbouncer=true>
   DB_SETUP_ON_STARTUP=false
   FRONTEND_DIR=
   ENVIRONMENT=production
   TRUST_PROXY=true
   COOKIE_SECURE=true
   ALLOWED_ORIGINS=https://seu-dominio.vercel.app
   APP_TIMEZONE=America/Sao_Paulo
   AI_ENABLED=true
   GEMINI_API_KEY=<chave do Google AI Studio>
   GEMINI_MODEL=gemini-3.8-flash
   AI_TIMEOUT_SECONDS=45
   AI_RATE_LIMIT_PER_HOUR=10
   ```
   `TRUST_PROXY=true` é essencial: sem ele o CSRF compara `Origin=https://...` com `public_origin=http://...` e todo POST devolve 403. Mantenha frontend e API no **mesmo domínio**: `frontend/static/js/api.js` usa `credentials: "same-origin"` e o CSP usa `connect-src 'self'`; separar domínios exige CORS, `SameSite=None; Secure` e ajuste do CSP. Não coloque `GEMINI_API_KEY` no frontend nem commite o `.env`. `.python-version` fixa Python 3.13 (mesmo do lock e do CI) e `.vercelignore` mantém `.env`, `*.db`, testes e caches fora do bundle.

4. Faça o deploy (painel ou CLI):
   ```bash
   vercel
   vercel --prod
   ```
   O `vercel.json` declara os serviços e as rewrites: `/health` e `/api/(.*)` vão para `backend`; todo o resto vai para `frontend`. O `maxDuration=60` ficou dentro do serviço `backend` (`app/main.py`). Não há **bindings**: o navegador chama a API por `/api/*` no mesmo domínio e nenhum código server-side chama o outro serviço. Os headers de segurança do site foram replicados no serviço estático, pois arquivos servidos pelo CDN não passam pelo middleware do FastAPI. Use `vercel dev` para subir os dois serviços juntos. `AI_TIMEOUT_SECONDS` deve ficar bem abaixo de `maxDuration` para não devolver 504.

5. Valide no preview: `/`, `/cards.html`, `/static/js/api.js`, `/static/css/tokens.css`, `/favicon.ico`, `/health`, `/api/auth/me`. O `/health` agora faz `SELECT 1` e devolve **503** se o banco estiver indisponível. Confirme também um cadastro/login (cookies) e uma análise de IA com usuário liberado.

6. O banco local `backend/data/study.db` **não** é copiado automaticamente. Para produção comece com um banco limpo e crie os usuários novamente. Se precisar levar dados de teste, exporte/importe manualmente — não existe script automático.

7. Os limites de login/cadastro e de análise são atômicos no Postgres (`pg_advisory_xact_lock`): a contagem e a gravação da tentativa/reserva acontecem na mesma transação. Em SQLite os testes seguem sem lock.

8. Mudanças futuras de schema devem virar migrações versionadas (Alembic). Por ora, `setup_db.py` é o ponto único de criação do schema. Limpeza de sessões expiradas e `auth_attempts` antigos precisa de um agendador externo (Vercel Cron ou `pg_cron`), nunca de uma thread dentro da função.
