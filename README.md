# Dellivery NDR Rescue

Contacts customers whose cash-on-delivery parcel failed, fixes the problem in chat (English, Hinglish, Hindi, Tamil), and writes confirmed outcomes back to the TMS.

- **Web app:** https://dellivery-ndr-rescue-one-azure.vercel.app
- **Ops Console:** https://dellivery-ndr-rescue-one-azure.vercel.app/ops
- **Backend:** https://dellivery-ndr-rescue-ksn2.onrender.com
- **Source code:** https://github.com/Codingorsomething/dellivery-ndr-rescue
- **Discovery note:** [docs/discovery.md](docs/discovery.md)

## Live demo and evaluator access

### Customer-facing app
Open the deployed web app: https://dellivery-ndr-rescue-one-azure.vercel.app

### Operations console

- **Ops Console:** https://dellivery-ndr-rescue-one-azure.vercel.app/ops
- **OPS API KEY:** `J0GIiD375TVPGdptgvE7WqaiPoa8ggdZbOzoaRGns6k` **(For demo only)**

Use the Ops Console link and enter the demo key to view the operations dashboard, conversations, and available operations controls. This credential is published only to support evaluator access to the sandbox demo. Do not reuse it for any other service. Rotate it after judging.

### Backend and evaluator API

- **Backend / evaluator API base URL:** https://dellivery-ndr-rescue-ksn2.onrender.com
- **Health check:** https://dellivery-ndr-rescue-ksn2.onrender.com/health

The evaluator conversation endpoints are served by the Render backend:

- `POST https://dellivery-ndr-rescue-ksn2.onrender.com/api/eval/conversations`
  - JSON body: `{"awb": "<sandbox AWB>", "tms_api_key": "<TMS sandbox API key>"}`
- `POST https://dellivery-ndr-rescue-ksn2.onrender.com/api/eval/conversations/{conversation_id}/messages`
  - JSON body: `{"text": "<customer message>"}`

Evaluation endpoints are enabled in the deployed backend with `EVAL_HOOKS=1`.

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

Code decides every action. Rules handle most messages; Gemini or Groq are optional fallbacks for unclear messages.

## What it does

- TMS client with rate limiting, retries, pagination, and idempotency keys.
- Rescheduling (today to +3 days, excluding Sundays), address correction with pincode serviceability checks, prepaid switch, RTO, and opt-out.
- Explicit customer confirmation before delivery, address, payment, or return changes.
- Ops console with metrics, conversation list and details, human takeover, cost estimate, and brand settings.
- Browser voice call demo (no phone number is dialled).
- Per-brand tone, allowed actions, and opening language in `config/brands.json`.

## Run locally

Requires Python 3.12 and Node.js.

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
| `TMS_BASE_URL`, `TMS_API_KEY` | TMS sandbox connection |
| `DATABASE_URL` | PostgreSQL in production; SQLite locally |
| `OPS_API_KEY` | Protects the operations API routes |
| `EVAL_HOOKS` | Set to `1` to enable evaluator endpoints |
| `GEMINI_API_KEY`, `GROQ_API_KEY`, `GEMINI_MODEL`, `GROQ_MODEL` | Optional LLM fallback configuration |
| `TMS_WEBHOOK_SECRET` | Authenticates incoming NDR webhooks |
| `ENABLE_NDR_POLLING`, `NDR_POLL_INTERVAL_SECONDS` | Background polling configuration (polling is off by default) |
| `BRAND_CONFIG` | Optional alternative brand settings file |
| `NEXT_PUBLIC_API_URL` | Backend URL used by the frontend |

## Evaluation hooks

- `POST /api/eval/conversations` with `{"awb": "<sandbox AWB>", "tms_api_key": "<TMS sandbox API key>"}`
- `POST /api/eval/conversations/{id}/messages` with `{"text": "<customer message>"}`

## Tests and evaluation

```bash
python -m pytest tests
python -m scripts.evaluate_samples path/to/sample_conversations.jsonl
```

The offline evaluation uses a temporary database, a fake TMS, and no LLM. It scored **48.3% before tuning and 100% after tuning** on the same 300 samples. The rules were tuned on these samples, so this result does not measure accuracy on unseen messages.

## Cost per rescued shipment

`GET /api/ops/costs` estimates LLM, messaging, and human-handoff cost divided by rescued shipments. The rates are assumptions shown in the response and can be overridden through environment variables (see `app/costs.py`). "Rescued" means a confirmed fix, not a completed delivery.

## Known limitations

- Reminders are triggered by the test endpoint, not by a timer.
- Polling does not send opening messages.
- The Ops console has no filters, resolved rate, rescue percentage, or time-to-resolve metric.
- Phone numbers and emails are masked before LLM calls; names are not.
- Translations have not been reviewed by native speakers.
- Voice input requires Chrome or Edge; available voices depend on the device.
