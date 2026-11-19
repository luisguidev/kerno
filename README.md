# Kerno

WebAPP de estudo com três funções principais: dashboard semanal de cards, Regra de Feynman e minigame de cálculo mental. Backend em FastAPI + SQLModel, frontend em HTML/CSS/JavaScript puro servido pelo próprio FastAPI.

## Executar localmente

```bash
python -m pip install -r requirements.txt
cd backend
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Acesse `http://127.0.0.1:8000`. Para usar na LAN, `http://192.168.68.135:8000` (ou o IP atual da máquina). O cadastro é livre; cada usuário vê apenas suas matérias, cards, notas e recordes.

Copie `.env.example` para `.env` e ajuste se precisar. Variáveis principais:

| Variável | Uso |
| --- | --- |
| `DATABASE_URL` | URL do banco. Padrão: SQLite em `backend/data/study.db`. URLs `postgres://` são convertidas para `postgresql+psycopg://` |
| `DB_SETUP_ON_STARTUP` | `auto` cria tabelas só com SQLite; `true`/`false` forçam o comportamento. Use `false` na Vercel |
| `DB_SSLMODE` | `require` por padrão em Postgres; use `disable` em Postgres local sem SSL |
| `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` / `DB_POOL_RECYCLE` | Pool small para serverless (padrões: `1`, `2`, `1800`) |
| `FRONTEND_DIR` | Caminho do frontend; por padrão a pasta `frontend/` na raiz |
| `APP_TIMEZONE` | `America/Sao_Paulo` por padrão (fuso usado para definir a semana) |
| `COOKIE_SECURE` | `true` quando servir por HTTPS |
| `AI_ENABLED` | Liga/desliga a análise por IA (padrão: `false`) |
| `AI_MODE` | `local` (LM Studio na mesma máquina), `worker` (PC local puxa jobs do servidor) ou `relay` (túnel/agente remoto) |
| `LM_STUDIO_BASE_URL` | `http://127.0.0.1:1234/v1` por padrão |
| `AI_MODEL` | ID exato do modelo carregado no LM Studio |
| `AI_RELAY_URL` / `AI_RELAY_TOKEN` | Usados no modo `relay` |
| `AI_WORKER_TOKEN` | Segredo compartilhado entre servidor e worker no modo `worker` |
| `AI_WORKER_POLL_SECONDS` | Intervalo de consulta do worker (padrão: `3`) |
| `AI_CLAIM_LEASE_MINUTES` | Tempo após o qual um job travado volta para a fila (padrão: `10`) |
| `KERNO_APP_URL` | URL do app no Vercel, usada apenas pelo worker |
| `AI_RATE_LIMIT_PER_HOUR` | Limite de análises por usuário |

## Regras do dashboard

- A semana começa na segunda-feira. Cada card é alocado em `(semana, dia)`.
- Semana atual: criar, editar, mover, excluir e marcar como estudado. Os 7 dias aparecem juntos quando a resolução permite. O backlog fica na lateral, agrupado por área: arraste um card até o dia desejado (ou clique no card e depois no dia). Cards já alocados podem ser arrastados entre dias ou soltos de volta no backlog.
- Semana passada: histórico congelado para alocação; notas de Feynman continuam disponíveis.
- Semana futura: somente lembretes de revisão. Um card alocado na semana `W`, dia `D`, reaparece como revisão na semana `W+3`, mesmo dia `D`.
- A revisão pode ser marcada como feita e desfeita; ela não altera a alocação original.
- O status do card não é escolhido pelo usuário: começa como `backlog`, passa a `studying` quando o estudo é marcado e a `mastered` quando a revisão é concluída.

## Regra de Feynman e IA

Cada card pode ter várias versões de explicação. Na lateral, os cards aparecem agrupados por área: arraste o card até a área de explicação (ou clique nele). A nota **não** é autoavaliada: quando a IA estiver ativa, o LLM devolve nota de 0 a 10, pontos fortes, pontos a melhorar e recomendações. O resultado fica salvo por versão.

Para testes locais, use `AI_MODE=local`: o próprio FastAPI chama o LM Studio em `127.0.0.1:1234`. Em 6 GB de VRAM, o modelo recomendado é Qwen3 4B Instruct em Q4_K_M, com contexto de 2048 a 4096 e modo thinking desligado.

A IA começa desligada. Para liberar para um usuário específico:

```bash
sqlite3 backend/data/study.db "UPDATE users SET ai_allowed = 1 WHERE username = 'seu_usuario';"
AI_ENABLED=true AI_MODE=local uvicorn app.main:app --host 0.0.0.0 --port 8000
```

O endpoint `/api/ai/analyze/{note_id}` exige login, `ai_allowed`, flag ligada e rate limit; o frontend acompanha o job por polling.

### Modo worker para rede universitária/restrita

Quando o app estiver na Vercel e o LM Studio ficar em uma PC atrás de firewall, use `AI_MODE=worker`. A PC faz conexões **saídas** HTTPS para o próprio app, pega jobs pendentes, roda o modelo local e devolve o resultado. Não é necessário abrir portas, usar túnel ou expor o LM Studio.

No servidor:

```env
AI_ENABLED=true
AI_MODE=worker
AI_WORKER_TOKEN=<segredo longo e aleatório>
```

Na PC com LM Studio, crie `~/.config/kerno/worker.env` com permissão `600`:

```env
KERNO_APP_URL=https://seu-app.vercel.app
AI_WORKER_TOKEN=<mesmo segredo do servidor>
LM_STUDIO_BASE_URL=http://127.0.0.1:1234/v1
AI_MODEL=qwen/qwen3-4b
AI_WORKER_POLL_SECONDS=3
```

Se a universidade usar proxy HTTP, adicione `HTTPS_PROXY` ao mesmo arquivo. Para testar o worker manualmente, na raiz do repositório:

```bash
set -a
source ~/.config/kerno/worker.env
set +a
PYTHONPATH=backend python -m worker.main
```

Instale o serviço systemd do usuário:

```bash
mkdir -p ~/.config/systemd/user
cp worker/kerno-worker.service ~/.config/systemd/user/kerno-worker.service
loginctl enable-linger "$USER"
systemctl --user daemon-reload
systemctl --user enable --now kerno-worker
journalctl --user -u kerno-worker -f
```

Ajuste `WorkingDirectory` e `ExecStart` no arquivo `.service` se o repositório ou o virtualenv estiverem em outros caminhos.

O job fica `pending` enquanto a PC estiver fora. Se o worker parar no meio de uma análise, o lease expira após `AI_CLAIM_LEASE_MINUTES` e o job volta para a fila automaticamente.

## Cálculo mental

Operações disponíveis: adição, subtração, multiplicação, divisão exata, porcentagem, potenciação, radiciação e frações. Todas vêm marcadas por padrão — desmarque apenas as que não quer treinar. Intervalo fixo de **1 a 1000** (não configurável pelo usuário). Cada pergunta tem 4 alternativas com distratores plausíveis; frações mantêm o valor exato (por exemplo, `1/4 de 10` = `2.5`) e nunca truncam a resposta. A pontuação é `base por operação × bônus de velocidade × bônus de sequência`. Os modos são escolhidos em dois blocos lado a lado, com descrição: desafio de 10 cálculos e sobrevivência (termina no primeiro erro), com recordes de pontuação, tempo médio e sequência.

## Modelo de dados

`users`, `sessions`, `areas`, `subjects`, `study_cards`, `allocations`, `review_completions`, `feynman_notes`, `ai_analyses`, `ai_jobs`, `math_sessions`, `math_questions`. Toda consulta é filtrada por `user_id`. Áreas são normalizadas (maiúsculas, acentos e espaços), evitando `Matemática`, `Matematica` e `matematica` como entradas diferentes.

## Verificação

```bash
cd backend
python -m pytest -q
ruff check .
```

## Deploy: Vercel + Supabase

O SQLite local não persiste em serverless. O projeto já tem `api/index.py` (ASGI nativo da Vercel), `vercel.json`, `requirements.txt` na raiz e normalização de URL Postgres.

1. No Supabase, crie o projeto e pegue a URL **Transaction pooler** (porta `6543`). Exemplo:
   ```env
   DATABASE_URL=postgresql://postgres.<REF>:<SENHA_URLENCODED>@aws-0-<REGIAO>.pooler.supabase.com:6543/postgres?pgbouncer=true
   ```
   O código converte `postgres://` para `postgresql+psycopg://` e garante `sslmode=require`. Se a senha tiver `@`, `#`, `?` ou `/`, use a versão URL-encoded.

2. Crie as tabelas **uma vez** antes de publicar. Use a URL de conexão direta do Supabase (porta `5432`) para DDL:
   ```bash
   cd backend
   DATABASE_URL='postgresql://postgres:<SENHA>@<HOST_DIRETO>:5432/postgres' python setup_db.py
   ```
   Isso roda `create_all`, ajusta as colunas `ai_jobs` e normaliza as áreas antigas.

3. Na Vercel, configure o Root Directory como a raiz do repositório e as variáveis:
   ```env
   DATABASE_URL=<URL transaction pooler com pgbouncer=true>
   DB_SETUP_ON_STARTUP=false
   APP_TIMEZONE=America/Sao_Paulo
   COOKIE_SECURE=true
   AI_ENABLED=true
   AI_MODE=worker
   AI_WORKER_TOKEN=<mesmo token do worker.env>
   AI_RATE_LIMIT_PER_HOUR=10
   ```
   `KERNO_APP_URL`, `LM_STUDIO_BASE_URL` e `AI_MODEL` ficam apenas no `worker.env`, não na Vercel.

4. Faça o deploy (painel ou CLI):
   ```bash
   vercel
   vercel --prod
   ```
   Os arquivos em `frontend/` são servidos pelo próprio FastAPI em `/static`; `vercel.json` direciona todas as rotas para `api/index.py` e define `maxDuration=60`.

5. Valide com `GET https://<seu-app>.vercel.app/health`. Depois configure o worker na PC com LM Studio, conforme a seção “Modo worker para rede universitária/restrita”.

6. No modo `worker`, a Vercel nunca chama o LM Studio e não usa `BackgroundTask`: o endpoint só cria o job, e o PC o executa via HTTPS. O banco funciona como fila, com lease para recuperar jobs travados.

7. O banco local `backend/data/study.db` **não** é copiado automaticamente. Se quiser preservar os dados de teste, exporte antes e importe no Postgres. Para produção, comece com um banco limpo e crie os usuários novamente.

8. Mudanças futuras de schema devem virar migrações versionadas. Por ora, `setup_db.py` é o ponto único de criação/ajuste do schema; não deixe `DB_SETUP_ON_STARTUP=true` na Vercel.
