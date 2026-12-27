# Dellivery NDR Rescue

Contacts customers whose cash-on-delivery parcel failed, fixes the problem in chat (English, Hinglish, Hindi, Tamil) and writes the confirmed outcome back to the TMS.

- **Web app:** https://dellivery-ndr-rescue-one-azure.vercel.app (ops console at `/ops`)
- **Backend:** `https://dellivery-ndr-rescue-ksn2.onrender.com`
- **Discovery note:** [docs/discovery.md](docs/discovery.md)

## Architecture

```mermaid
flowchart LR
  TMS -->|poll / webhook| API[FastAPI orchestrator]
  Chat[Web chat / browser voice] <--> API
  API --> Rules[Rules, LLM fallback]
  API --> DB[(Database)]
  API -->|confirmed, idempotent writes| TMS
  Ops[Ops console] <--> API
```

Code decides every action. Rules read most messages; Gemini or Groq only help with unclear ones.

## What it does
- TMS client with rate limiting, retries, pagination and idempotency keys.
- Reschedule (today to +3 days, no Sundays), address correction with pincode serviceability check, prepaid switch, RTO, opt-out.
- Explicit confirmation before a delivery, address, payment or return change.
- Ops console: metrics, conversation list and view, human takeover, cost estimate, brand settings.
- Browser voice call (demo; no phone number is dialled).
- Per-brand tone, allowed actions and opening language in `config/brands.json`.

## Run locally
Needs Python 3.12 and Node.js.

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
alembic upgrade head
uvicorn app.main:app --reload --port 8000

cd frontend && npm install && npm run dev
```

## Environment variables

| Name | Purpose |
|---|---|
| `TMS_BASE_URL`, `TMS_API_KEY` | TMS sandbox |
| `DATABASE_URL` | PostgreSQL in production; SQLite locally |
| `OPS_API_KEY` | Protects the `/api/ops` routes |
| `EVAL_HOOKS` | `1` enables the evaluation endpoints |
| `GEMINI_API_KEY`, `GROQ_API_KEY`, `GEMINI_MODEL`, `GROQ_MODEL` | Optional LLM fallback |
| `TMS_WEBHOOK_SECRET` | Authenticates the NDR webhook |
| `ENABLE_NDR_POLLING`, `NDR_POLL_INTERVAL_SECONDS` | Background polling (off by default) |
| `BRAND_CONFIG` | Alternative brand settings file |
| `NEXT_PUBLIC_API_URL` | Frontend: backend URL |

## Evaluation hooks
- `POST /api/eval/conversations` with `{"awb", "tms_api_key"}`
- `POST /api/eval/conversations/{id}/messages` with `{"text"}`

## Tests and evaluation

```bash
python -m pytest tests
python -m scripts.evaluate_samples path/to/sample_conversations.jsonl
```

The offline evaluation uses a temporary database, a fake TMS and no LLM. It scored **48.3% before tuning and 100% after**, on the same 300 samples. The rules were tuned on these samples, so this does not measure accuracy on unseen messages.

## Cost per rescued shipment
`GET /api/ops/costs` estimates LLM, messaging and human-handoff cost divided by rescued shipments. The rates are assumptions, shown in the response and overridable by environment variables (see `app/costs.py`). "Rescued" means a confirmed fix, not a completed delivery.

## Known limitations
- The reminder is triggered by the test endpoint, not by a timer.
- Polling does not send opening messages.
- The ops console has no filters, resolved rate, rescue percentage or time to resolve.
- Phone numbers and emails are masked before LLM calls; names are not.
- Translations have not been reviewed by native speakers.
- Voice input needs Chrome or Edge; available voices depend on the device.
