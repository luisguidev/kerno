# Kerno

WebAPP de estudo com três funções principais: dashboard semanal de cards, Regra de Feynman e minigame de cálculo mental. Backend em FastAPI + SQLModel, frontend em HTML/CSS/JavaScript puro servido pelo próprio FastAPI.

O projeto roda em **Linux, macOS e Windows** com o mesmo código. Use `python -m ...` nos comandos para não depender de scripts no PATH nem de `source`/`export`.

## Executar localmente

```bash
python -m pip install -r requirements.txt
cd backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Acesse `http://127.0.0.1:8000`. Para usar na LAN, troque o host para `0.0.0.0` e acesse pelo IP da máquina (no Windows, o Firewall pode pedir permissão na primeira execução). O cadastro é livre; cada usuário vê apenas suas matérias, cards, notas e recordes.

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
| `COOKIE_SECURE` | `true` quando servir por HTTPS |
| `AI_ENABLED` | Liga/desliga a análise por IA (padrão: `false`) |
| `AI_PROVIDER` | Provedor de IA. Atualmente apenas `gemini` |
| `GEMINI_API_KEY` | Chave de API do Google AI Studio (necessária quando `AI_ENABLED=true`) |
| `GEMINI_MODEL` | Modelo Gemini usado (padrão: `gemini-3.8-flash`). Modelos antigos como `gemini-2.5-flash` não estão mais disponíveis para novos projetos |
| `AI_TIMEOUT_SECONDS` | Timeout da chamada ao Gemini (padrão: `60`) |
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

Operações disponíveis: adição, subtração, multiplicação, divisão exata, porcentagem, potenciação, radiciação e frações. Todas vêm marcadas por padrão — desmarque apenas as que não quer treinar. Intervalo fixo de **1 a 1000** (não configurável pelo usuário). Cada pergunta tem 4 alternativas com distratores plausíveis; frações mantêm o valor exato (por exemplo, `1/4 de 10` = `2.5`) e nunca truncam a resposta. A pontuação é `base por operação × bônus de velocidade × bônus de sequência`. Os modos são escolhidos em dois blocos lado a lado, com descrição: desafio de 10 cálculos e sobrevivência (termina no primeiro erro), com recordes de pontuação, tempo médio e sequência.

## Modelo de dados

`users`, `sessions`, `areas`, `subjects`, `study_cards`, `allocations`, `review_completions`, `feynman_notes`, `ai_analyses`, `math_sessions`, `math_questions`. Toda consulta é filtrada por `user_id`. Áreas são normalizadas (maiúsculas, acentos e espaços), evitando `Matemática`, `Matematica` e `matematica` como entradas diferentes.

## Verificação

```bash
python -m pytest -q
python -m ruff check .
```

Rode os dois comandos dentro de `backend/` ou na raiz (o `requirements.txt` da raiz inclui o do backend).

## Deploy: Vercel + Supabase

O SQLite local não persiste em serverless. O projeto já tem `api/index.py` (ASGI nativo da Vercel), `vercel.json`, `requirements.txt` na raiz e normalização de URL Postgres.

1. No Supabase, crie o projeto e pegue a URL **Transaction pooler** (porta `6543`). Exemplo:
   ```env
   DATABASE_URL=postgresql://postgres.<REF>:<SENHA_URLENCODED>@aws-0-<REGIAO>.pooler.supabase.com:6543/postgres?pgbouncer=true
   ```
   O código converte `postgres://` para `postgresql+psycopg://` e garante `sslmode=require`. Se a senha tiver `@`, `#`, `?` ou `/`, use a versão URL-encoded.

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

   Isso roda `create_all` e normaliza as áreas antigas. Se você vinha da versão com worker, a tabela antiga `ai_jobs` pode continuar no banco — ela simplesmente não é mais usada (o `create_all` não remove tabelas).

3. Na Vercel, configure o Root Directory como a raiz do repositório e as variáveis:
   ```env
   DATABASE_URL=<URL transaction pooler com pgbouncer=true>
   DB_SETUP_ON_STARTUP=false
   APP_TIMEZONE=America/Sao_Paulo
   COOKIE_SECURE=true
   AI_ENABLED=true
   GEMINI_API_KEY=<chave do Google AI Studio>
   GEMINI_MODEL=gemini-3.8-flash
   AI_RATE_LIMIT_PER_HOUR=10
   ```
   Não coloque `GEMINI_API_KEY` no frontend nem commite o `.env`.

4. Faça o deploy (painel ou CLI):
   ```bash
   vercel
   vercel --prod
   ```
   Os arquivos em `frontend/` são servidos pelo próprio FastAPI em `/static`; `vercel.json` direciona todas as rotas para `api/index.py` e define `maxDuration=60` (a análise do Gemini é síncrona e precisa desse tempo).

5. Valide com `GET https://<seu-app>.vercel.app/health` e faça uma análise de teste com um usuário liberado.

6. O banco local `backend/data/study.db` **não** é copiado automaticamente. Se quiser preservar os dados de teste, exporte antes e importe no Postgres. Para produção, comece com um banco limpo e crie os usuários novamente.

7. Mudanças futuras de schema devem virar migrações versionadas. Por ora, `setup_db.py` é o ponto único de criação do schema; não deixe `DB_SETUP_ON_STARTUP=true` na Vercel.
