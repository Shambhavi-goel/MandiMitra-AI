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
# Edit .env and set GEMINI_API_KEY and DEMO_PIN
```

### 2. Run

```bash
docker compose up
```

- Dashboard: http://localhost:5173 (sign in with your configured DEMO_PIN; the example uses 1234)
- API docs: http://localhost:8000/docs
- API: http://localhost:8000

### 3. Reset for demo

```bash
# Example PIN for a local synthetic demo only.
curl -c demo-session.cookie -H 'Content-Type: application/json' \
  -d '{"pin":"1234"}' http://localhost:8000/api/session/login
curl -b demo-session.cookie -X POST http://localhost:8000/api/dev/reset
rm demo-session.cookie
```

---

## Development (without Docker)

### Backend

```bash
cd backend
pip install -e ".[dev]"
# Start PostgreSQL separately and initialize app/models/schema.sql and seed.sql.
# Point DATABASE_URL at the local test database; load the root .env explicitly.
uvicorn app.main:app --reload --env-file ../.env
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
# Run scenarios against a dedicated, disposable PostgreSQL database.
# WARNING: scenario fixtures truncate and re-seed the configured database.
DATABASE_URL=postgresql://mandi:mandi@localhost:5432/mandi pytest tests/ -v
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
3. `confirm_action(token)` → server gate checks for a separate explicit Hindi/Hinglish/English approval after a completed model turn; an authenticated dashboard click can also approve explicitly.
4. Lock the pending action and re-check stock, credit, expiry, session ownership and duplicate fingerprint; verify persisted rows and write the audit record in the same transaction.
5. Return the verified receipt and publish dashboard events only after the database transaction commits.

The model cannot supply dashboard approval as a tool argument. An unintelligible, negative or corrective response does not authorize a voice write. No payment is transferred and approved supplier orders are stored locally; the prototype does not contact suppliers.

## Entity Resolution

Fuzzy product and customer matching via `pg_trgm`:
- Normalise query (lowercase, collapse vowels, strip fillers)
- Trigram similarity against canonical name + all aliases
- Accept top match if score ≥ 0.55 and margin over second ≥ 0.15. Shared customer first names are deliberately ambiguous.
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
| `DEMO_PIN` | Local operator PIN (change the sample value; not production authentication) |

## Day-0 Spike (Do First)

Before building anything on top of the Live API:
1. Default model is now `gemini-live-1`, listed in [Google's Live API docs](https://ai.google.dev/gemini-api/docs/live). Override it if your account requires another compatible Live model.
2. With a valid server-side API key, run a minimal session: speak Hindi → get audio reply → one tool-call round trip.
3. SDK `google-genai==3.12.0` is pinned and its configuration was validated locally; live compatibility still needs the actual key and microphone test.

## Demo Reset

POST `/api/dev/reset` truncates and re-seeds all tables to the demo state.
Every rehearsal should start with a reset.


## Prototype validation and limits

- The Docker services bind to loopback for a local-only synthetic-data demo. The PIN uses an in-memory, HTTP-only session cookie; restarting the API ends sessions. Do not expose this prototype publicly or use real customer records without proper authentication, tenant isolation, rate limiting and deployment security.
- Tool response latency is distinct from conversational latency. The latter is sampled from receipt of a finalized user transcript to the first model audio chunk; it is not full microphone-to-speaker latency.
- For voice approval, the gate requires a completed model turn and explicit user affirmation. It does not independently verify the semantic accuracy of every spoken read-back; the dashboard always shows the backend proposal.
- Unit and tool-level PostgreSQL tests do not measure speech recognition, acoustic robustness, intent extraction or real Gemini response latency. See [Implementation progress](IMPLEMENTATION_PROGRESS.md) for the current state and next steps.
