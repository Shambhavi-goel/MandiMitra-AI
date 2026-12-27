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

The default recognizer is now **Whisper Small (multilingual)**, running on the
local CPU with INT8 inference, beam size 5 and a short retail vocabulary hint.
No training is required. If upgrading from a previous version, update the
existing root `.env` (do not replace your PIN or database settings):

```dotenv
OFFLINE_MODEL_SIZE=small
OFFLINE_MODEL_PATH=local_models/whisper-small
OFFLINE_CPU_THREADS=4
OFFLINE_BEAM_SIZE=5
OFFLINE_RETAIL_HINTS=true
```

Run `docker compose up --build` after updating the code and configuration.
In a second terminal, keep Compose running and prepare the multilingual model:

```powershell
docker compose exec api python -m app.voice.prepare_model
```

This one-time download retrieves public pretrained speech-recognition model
files, not a hosted AI service, and stores them under
`backend/local_models/whisper-small` in the project directory. The old Tiny
directory remains untouched; the legacy standard path is redirected to the
configured model's standard directory. Internet is needed for preparation, not
for inference. No microphone recordings are uploaded. After preparation,
refresh the dashboard and sign in again if necessary. Confirm that it shows
Whisper Small and the model files are ready. Select Hindi for primarily Hindi
speech, English for English, or Auto for mixed speech. Tap to record, tap again
to stop, then review and correct the transcript before sending. The recorder
limits each command to 15 seconds.

If Small is too slow on your CPU, set `OFFLINE_MODEL_SIZE=base` or `tiny` and
the corresponding standard path (`local_models/whisper-base` or
`local_models/whisper-tiny`), recreate the API container, and prepare that
model. Model folders are separate; do not rename Tiny weights as Small.
You can lower `OFFLINE_BEAM_SIZE` to 3 or disable `OFFLINE_RETAIL_HINTS` for
comparison if hints appear to bias the transcript incorrectly.

The typed-command interface works even if the model download fails. Replies
are now generated in Hindi from structured database results, including stock,
prices, balances, proposed transactions, verified receipts and clarification
questions. The Hindi read-aloud option prefers an installed local Hindi
browser voice and falls back to the Hindi eSpeak NG synthesizer bundled in the
API Docker image. The fallback sounds more robotic than a neural voice, but
runs fully offline and does not need a separate speech model or API key. Enable
**हिंदी में जवाब सुनें**, or use **Replay Hindi reply** if automatic playback is
blocked. Rebuild the API image after this update to install the synthesizer:

```powershell
docker compose up --build
```

Your existing Whisper Small weights and database volume are preserved. For
speech recognition errors, select Hindi for Hindi-dominant speech (including
many Hinglish commands) and English for English-dominant speech; carefully
review the transcript. Try the following read-only questions:

- आशीर्वाद आटा कितना बचा है?
- सफोला रिफाइंड ऑयल कितना बचा है?
- शक्ति आटा का स्टॉक बताओ।

The resolver matches normalized brand aliases against existing catalog rows
and offers a choice if a generic request has several matching brands. Known
recognition spellings are handled without changing the catalog or requiring
demo data resets. An explicitly observed garbled brand phrase is eligible
only for read-only lookup, not a sale or other write. Recognition is still
imperfect; never approve a proposal whose name, quantity or amount is wrong.
Speech accuracy and speed depend on hardware, language and noise. Once the
speech model is installed, inference and Hindi read-aloud both work offline.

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
| OFFLINE_MODEL_SIZE | Multilingual model: tiny, base, small (default), or medium |
| OFFLINE_MODEL_PATH | Optional custom directory; standard paths follow OFFLINE_MODEL_SIZE (default local_models/whisper-small) |
| OFFLINE_CPU_THREADS | CPU threads for speech recognition (default 4) |
| OFFLINE_BEAM_SIZE | Decoding beam size (default 5; range 1–8) |
| OFFLINE_RETAIL_HINTS | Enable fixed, short bilingual vocabulary hints (default true) |
| DATABASE_URL | PostgreSQL connection string |
| PENDING_TTL_SECONDS | Pending action expiry (default 120) |
| DUP_WINDOW_SECONDS | Duplicate detection window (default 90) |
| SHOP_ID | Shop identifier |
| DEMO_PIN | Local operator PIN, not production authentication |

## Prototype limitations

This is a local synthetic-data demo. The PIN uses an in-memory session cookie. The assistant only supports defined retail command patterns and limited Hindi vocabulary, not unrestricted conversation. No live microphone accuracy, acoustic robustness, or end-to-end speech latency targets are claimed. Dashboard tool latency refers to server tool execution, not microphone-to-speaker timing. Do not deploy publicly or enter real customer records without appropriate authentication, isolation and deployment security.

See [implementation progress](IMPLEMENTATION_PROGRESS.md).
