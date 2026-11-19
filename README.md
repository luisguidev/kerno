# Kerno

WebAPP de estudo com três funções principais: dashboard semanal de cards, Regra de Feynman e minigame de cálculo mental. Backend em FastAPI + SQLModel, frontend em HTML/CSS/JavaScript puro servido pelo próprio FastAPI.

## Executar localmente

```bash
python -m pip install -r backend/requirements.txt
cd backend
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Acesse `http://127.0.0.1:8000`. Para usar na LAN, `http://192.168.68.135:8000` (ou o IP atual da máquina). O cadastro é livre; cada usuário vê apenas suas matérias, cards, notas e recordes.

Copie `.env.example` para `.env` e ajuste se precisar. Variáveis principais:

| Variável | Uso |
| --- | --- |
| `DATABASE_URL` | URL do banco. Padrão: SQLite em `backend/data/study.db` |
| `APP_TIMEZONE` | `America/Sao_Paulo` por padrão (fuso usado para definir a semana) |
| `COOKIE_SECURE` | `true` quando servir por HTTPS |
| `AI_ENABLED` | Liga/desliga a análise por IA (padrão: `false`) |
| `AI_MODE` | `local` (LM Studio na mesma máquina) ou `relay` (túnel/agente remoto) |
| `LM_STUDIO_BASE_URL` | `http://127.0.0.1:1234/v1` por padrão |
| `AI_RELAY_URL` / `AI_RELAY_TOKEN` | Usados no modo `relay` |
| `AI_RATE_LIMIT_PER_HOUR` | Limite de análises por usuário |

## Regras do dashboard

- A semana começa na segunda-feira. Cada card é alocado em `(semana, dia)`.
- Semana atual: criar, editar, mover, excluir e marcar como estudado. Os 7 dias aparecem juntos quando a resolução permite. O backlog fica na lateral, agrupado por área: arraste um card até o dia desejado (ou clique no card e depois no dia). Cards já alocados podem ser arrastados entre dias ou soltos de volta no backlog.
- Semana passada: histórico congelado para alocação; notas de Feynman continuam disponíveis.
- Semana futura: somente lembretes de revisão. Um card alocado na semana `W`, dia `D`, reaparece como revisão na semana `W+3`, mesmo dia `D`.
- A revisão pode ser marcada como feita e desfeita; ela não altera a alocação original.
- O status do card não é escolhido pelo usuário: começa como `backlog`, passa a `studying` quando o estudo é marcado e a `mastered` quando a revisão é concluída.

## Regra de Feynman e IA

Cada card pode ter várias versões de explicação. Na lateral, os cards aparecem agrupados por área: arraste o card até a área de explicação (ou clique nele). A nota **não** é autoavaliada: quando a IA estiver ativa, o LLM do LM Studio devolve nota de 0 a 10, pontos fortes, pontos a melhorar e recomendações. O resultado fica salvo por versão.

A IA começa desligada. Para liberar para um usuário específico:

```bash
sqlite3 backend/data/study.db "UPDATE users SET ai_allowed = 1 WHERE username = 'seu_usuario';"
AI_ENABLED=true uvicorn app.main:app --host 0.0.0.0 --port 8000
```

O LM Studio deve rodar com o servidor OpenAI-compatible em `127.0.0.1:1234`. A porta dele nunca deve ser exposta: só o backend chama o LM Studio. O endpoint `/api/ai/analyze/{note_id}` exige login, `ai_allowed`, flag ligada e rate limit; o frontend acompanha o job por polling.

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

## Caminho futuro: Vercel + LM Studio

O SQLite local não persiste em serverless. Para publicar na Vercel:

1. Trocar `DATABASE_URL` para Postgres gerenciado (Neon/Supabase). O código já usa SQLModel e não depende de recursos específicos do SQLite.
2. Servir `frontend/` como estático e adicionar um adaptador ASGI fino (`mangum`) apontando para `app.main:app`; as rotas não mudam.
3. Manter `COOKIE_SECURE=true` e gerar segredos de sessão no provedor.
4. Para continuar usando o LM Studio da sua PC: rodar nela um agente com conexão **outbound** (Cloudflare Tunnel com Access/service token, ou túnel WebSocket autenticado). O backend na Vercel chama `AI_RELAY_URL` com `AI_RELAY_TOKEN`; o agente repassa a requisição para `127.0.0.1:1234` e devolve o JSON. A allowlist de usuários continua no banco, então mesmo com a URL do túnel vazada, somente usuários permitidos conseguem disparar análises.
5. O padrão de job + polling já implementado funciona igual nos dois cenários; no modo remoto, substitua a `BackgroundTask` por uma fila gerenciada se o provedor não garantir execução em background.
