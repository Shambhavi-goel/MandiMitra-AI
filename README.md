# MandiMitra AI

Voice-driven business operations agent for micro-retailers (kirana shops).

**Stack:** Gemini Live · FastAPI · PostgreSQL · React + Vite · Tailwind

---

## Quick Start

### Prerequisites
- Docker Desktop
- A Gemini API key with Live API access

### 1. Configure

```bash
cp .env.example .env
# Edit .env and set GEMINI_API_KEY
```

### 2. Run

```bash
docker compose up
```

- Dashboard: http://localhost:5173
- API docs: http://localhost:8000/docs
- API: http://localhost:8000

### 3. Reset for demo

```bash
curl -X POST http://localhost:8000/api/dev/reset
```

---

## Development (without Docker)

### Backend

```bash
cd backend
pip install -e ".[dev]"
# Start PostgreSQL separately and set DATABASE_URL in .env
uvicorn app.main:app --reload
```

### Frontend

```bash
cd web
npm install
npm run dev
```

### Run tests

```bash
cd backend
pytest tests/unit/ -v
```

---

## Architecture

```
Browser (PWA)         Gemini Live (native audio)
mic, speaker, UI  <-> intent, dialogue, tool calls
       |                        |
       +--------[WS /ws/voice]--+
                      |
              Voice Gateway (FastAPI)
              session state | confirm gate | dispatcher
                      |
              Business Services
              resolver, sales, ledger, procurement
                      |
                 PostgreSQL
                      |
              Dashboard (SSE /events)
```

## Five Workflows

| Workflow | Description |
|----------|-------------|
| A | Voice-based sale — updates stock, optionally adds to customer udhaar |
| B | Customer repayment — reduces udhaar balance |
| C | Stock check + reorder suggestion — creates draft purchase order |
| D | Multi-action sale with udhaar and concurrent stock check |
| E | Daily summary — totals, top items, low stock, debtors |

## Safety Engine

Every financial write requires a two-phase commit:
1. `propose_*` → creates a pending action with a summary
2. Agent reads back the summary and asks for confirmation
3. `confirm_action(token)` → server gate checks for affirmative user turn, then commits atomically
4. Post-commit verifier re-reads rows and sets `verified=true`

No write can occur without a confirmed user affirmation. The LLM cannot bypass this gate.

## Entity Resolution

Fuzzy product and customer matching via `pg_trgm`:
- Normalise query (lowercase, collapse vowels, strip fillers)
- Trigram similarity against canonical name + all aliases
- Accept top match if score ≥ 0.55 and margin over second ≥ 0.15
- Otherwise return `ambiguous` and ask the merchant to clarify

## Configuration

| Variable | Description |
|----------|-------------|
| `GEMINI_API_KEY` | Server-side only |
| `GEMINI_LIVE_MODEL` | Live model ID (check Google docs for current name) |
| `GEMINI_VOICE` | Prebuilt voice name (e.g. `Kore`) |
| `DATABASE_URL` | PostgreSQL connection string |
| `PENDING_TTL_SECONDS` | How long a pending action stays open (default 120) |
| `DUP_WINDOW_SECONDS` | Duplicate detection window (default 90) |
| `SHOP_ID` | Shop identifier for multi-tenancy extension |

## Day-0 Spike (Do First)

Before building anything on top of the Live API:
1. Confirm the current `GEMINI_LIVE_MODEL` ID in Google's documentation
2. Run a minimal session: speak Hindi → get audio reply → one dummy function call round trip
3. Pin `google-genai` version in `pyproject.toml` after the spike succeeds

## Demo Reset

POST `/api/dev/reset` truncates and re-seeds all tables to the demo state.
Every rehearsal should start with a reset.
