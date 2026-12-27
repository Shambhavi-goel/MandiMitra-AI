# MandiMitra AI

A local-first business operations assistant for micro-retailers (kirana shops).

**Stack:** local Whisper speech recognition · deterministic retail command parser · FastAPI · PostgreSQL · React + Vite · Tailwind

## Quick start

### 1. Configure

Install Docker Desktop and open a terminal at the repository root. Copy the example environment file only if you don't have one already.

PowerShell:

```powershell
Copy-Item .env.example .env
```

Set your own `DEMO_PIN` in `.env`. No cloud AI account or API key is required. If upgrading from the earlier prototype, remove the obsolete `GEMINI_*` entries from the local environment file. Never commit `.env`.

### 2. Run

```powershell
docker compose up --build
```

- Dashboard: http://localhost:5173 (sign in with your configured PIN; the example uses 1234)
- API docs: http://localhost:8000/docs

The PostgreSQL service is reachable internally by the API, without exposing port 5432 on Windows. Existing database volumes are preserved.

### 3. Try typed commands

From the **Local Assistant** on the dashboard, type a command or select an example, then select **Send command**.

| Workflow | Example |
|---|---|
| A: Sale | Sell 2 kg rice to Ramesh Kumar |
| B: Repayment | Repay 300 for Suresh Kumar |
| C: Reorder | Reorder mustard oil |
| D: Sale + credit + stock | Rohit Sharma ko 2 litre mustard oil aur 1 kilo sugar diya, 200 udhaar mein add karo, aur sugar ka stock bhi check karna |
| E: Daily summary | Today's summary |

A customer or product ambiguity requires a more specific name. For financial writes, review the pending transaction card before selecting **Approve** or **Reject**. A reorder suggestion saves a local draft, not an external order. Approval of a draft can be proposed with `Approve order #12 qty 20` (use an actual draft ID).

### 4. Enable microphone input (optional)

In a second terminal, keep Compose running and prepare the small multilingual model:

```powershell
docker compose exec api python -m app.voice.prepare_model
```

This one-time download retrieves public speech-recognition model files, not a hosted AI service. It requires internet access and stores files under `backend/local_models/whisper-tiny` in the project directory. It does not send microphone recordings anywhere. After model preparation, refresh the dashboard. Select Hindi, English, or Auto, allow the microphone, tap to record, then tap again to stop. Review and correct the transcript before sending. The recorder limits each command to 15 seconds.

The typed-command interface works even if the model download fails. Optional read-aloud uses only an installed local English voice exposed by the browser; availability varies by device. Speech accuracy and speed depend on hardware, language, and noise. You do not need a network connection for assistant inference once the model is installed.

### 5. Stop the demo

Press Ctrl+C in the Compose terminal, or run `docker compose stop` from another terminal. These preserve the database volume; do not use `down -v` unless you intentionally want to delete the demo data.

## Architecture

```
Browser: record / type / review
              |
     local transcription (optional)
     CPU Whisper, local model files
              |
       reviewed text command
              |
      deterministic intent parser
              |
    existing dispatcher and safety gate
              |
    retail services and PostgreSQL
              |
    receipt, pending approvals, SSE
```

All microphone audio is processed by the local backend. Transcription alone cannot invoke a retail operation. The parser supports specific retail phrases in English, Hindi and Hinglish; it is not an open-ended LLM or continuous conversational assistant.

## Transaction safety

1. `propose_*` creates a pending action with a summary.
2. The authenticated operator reviews the summary and explicitly clicks Approve or Reject.
3. The backend checks the token, expiry, session ownership, duplicate fingerprint, stock and credit limits, locking relevant rows.
4. Verification and audit records are saved in the same transaction; receipts and dashboard events are returned after commit.

Typed or spoken approval words do not authorize a write. No payment is transferred; purchase orders stay local and are not sent to suppliers. Fuzzy entity resolution uses PostgreSQL pg_trgm and aliases; ambiguous matches require clarification.

## Development without Docker

Backend (inside a Python virtual environment, from `backend`):

```bash
pip install -e ".[dev]"
# Initialize a dedicated PostgreSQL database with app/models/schema.sql and seed.sql.
# Set DATABASE_URL to that database rather than the Compose service name.
uvicorn app.main:app --reload --env-file ../.env
```

Frontend (in `web`):

```bash
npm ci
npm run dev
```

## Tests

```bash
# In backend:
pytest tests/unit/ -v
# WARNING: scenario fixtures truncate and re-seed the configured database.
# Use a dedicated, disposable PostgreSQL database, never real shop data.
DATABASE_URL=postgresql://mandi:mandi@localhost:5432/mandi_test pytest tests/ -v
# Optional local transcription test after preparing the model:
python tests/audio/replay_harness.py sample.wav --language hi
```

## Configuration

| Variable | Description |
|---|---|
| OFFLINE_MODEL_PATH | Path to the prepared model (default local_models/whisper-tiny) |
| OFFLINE_CPU_THREADS | CPU threads for speech recognition (default 4) |
| DATABASE_URL | PostgreSQL connection string |
| PENDING_TTL_SECONDS | Pending action expiry (default 120) |
| DUP_WINDOW_SECONDS | Duplicate detection window (default 90) |
| SHOP_ID | Shop identifier |
| DEMO_PIN | Local operator PIN, not production authentication |

## Prototype limitations

This is a local synthetic-data demo. The PIN uses an in-memory session cookie. The assistant only supports defined retail command patterns and limited Hindi vocabulary, not unrestricted conversation. No live microphone accuracy, acoustic robustness, or end-to-end speech latency targets are claimed. Dashboard tool latency refers to server tool execution, not microphone-to-speaker timing. Do not deploy publicly or enter real customer records without appropriate authentication, isolation and deployment security.

See [implementation progress](IMPLEMENTATION_PROGRESS.md).
