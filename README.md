# Dellivery NDR Rescue

Contacts customers whose cash-on-delivery parcel failed, fixes the problem in chat (English, Hinglish, Hindi, Tamil), and writes confirmed outcomes back to the TMS.

* **Web app:** https://dellivery-ndr-rescue-one-azure.vercel.app \[Use any Evaluator Demo Credentials given below in the table for accurate AWB and PINCODE]
* **Ops Console:** https://dellivery-ndr-rescue-one-azure.vercel.app/ops \[Refer Evaluator Access for access key]
* **Backend:** https://dellivery-ndr-rescue-ksn2.onrender.com
* **Source code:** https://github.com/Codingorsomething/dellivery-ndr-rescue
* **Discovery note:** [docs/discovery.md](docs/discovery.md)

## Live demo and evaluator access

### Customer-facing app

Open the deployed web app: https://dellivery-ndr-rescue-one-azure.vercel.app

### Operations console

* **Ops Console:** https://dellivery-ndr-rescue-one-azure.vercel.app/ops
* **OPS API KEY:** `J0GIiD375TVPGdptgvE7WqaiPoa8ggdZbOzoaRGns6k` **(For demo only)**

Use the Ops Console link and enter the demo key to view the operations dashboard, conversations, and available operations controls. This credential is published only to support evaluator access to the sandbox demo. Do not reuse it for any other service. Rotate it after judging.

### Backend and evaluator API

* **Backend / evaluator API base URL:** https://dellivery-ndr-rescue-ksn2.onrender.com
* **Health check:** https://dellivery-ndr-rescue-ksn2.onrender.com/health

The evaluator conversation endpoints are served by the Render backend:

* `POST https://dellivery-ndr-rescue-ksn2.onrender.com/api/eval/conversations`

  * JSON body: `{"awb": "<sandbox AWB>", "tms\\\_api\\\_key": "<TMS sandbox API key>"}`
* `POST https://dellivery-ndr-rescue-ksn2.onrender.com/api/eval/conversations/{conversation\\\_id}/messages`

  * JSON body: `{"text": "<customer message>"}`

Evaluation endpoints are enabled in the deployed backend with `EVAL\\\_HOOKS=1`.





\## Evaluator Demo Credentials



The following 19 sandbox AWB–pincode pairs are reserved exclusively for evaluator demonstrations.



\*\*How to test:\*\*

1\. Open the deployed customer-facing web app.

2\. Enter any one of the AWB numbers below.

3\. Enter the corresponding pincode: `400013`.

4\. Follow the customer conversation to test the NDR rescue flow.



| # | AWB | Pincode |

|---|---|---|

| 01 | `DLVSECA0A6FA` | `400013` |

| 02 | `DLVS7C11E2B9` | `400013` |

| 03 | `DLVS18C633E2` | `400013` |

| 04 | `DLVS9931117C` | `400013` |

| 05 | `DLVSD8C8F4C8` | `400013` |

| 06 | `DLVS9D353755` | `400013` |

| 07 | `DLVSDDB03F82` | `400013` |

| 08 | `DLVS5AC14488` | `400013` |

| 09 | `DLVSE81E37D6` | `400013` |

| 10 | `DLVSEDFB2B31` | `400013` |

| 11 | `DLVSEBF30FCB` | `400013` |

| 12 | `DLVS7CFD629D` | `400013` |

| 13 | `DLVS5D608C9E` | `400013` |

| 14 | `DLVS4EE7168B` | `400013` |

| 15 | `DLVS712B1EA3` | `400013` |

| 16 | `DLVSE17637C6` | `400013` |

| 17 | `DLVSEB9C3555` | `400013` |

| 18 | `DLVS545B569A` | `400013` |

| 19 | `DLVS3F98938B` | `400013` |



\*\*Important:\*\* These AWBs are reserved exclusively for evaluator demonstrations. Please do not use them for internal testing or development.

## Architecture

```mermaid
flowchart LR
  TMS -->|poll / webhook| API\\\[FastAPI orchestrator]
  Chat\\\[Web chat / browser voice] <--> API
  API --> Rules\\\[Rules, LLM fallback]
  API --> DB\\\[(Database)]
  API -->|confirmed, idempotent writes| TMS
  Ops\\\[Ops console] <--> API
```

Code decides every action. Rules handle most messages; Gemini or Groq are optional fallbacks for unclear messages.

## What it does

* TMS client with rate limiting, retries, pagination, and idempotency keys.
* Rescheduling (today to +3 days, excluding Sundays), address correction with pincode serviceability checks, prepaid switch, RTO, and opt-out.
* Explicit customer confirmation before delivery, address, payment, or return changes.
* Ops console with metrics, conversation list and details, human takeover, cost estimate, and brand settings.
* Browser voice call demo (no phone number is dialled).
* Per-brand tone, allowed actions, and opening language in `config/brands.json`.

## Run locally

Requires Python 3.12 and Node.js.

```bash
python -m venv .venv \\\&\\\& source .venv/bin/activate   # Windows: .venv\\\\Scripts\\\\activate
pip install -r requirements.txt
cp .env.example .env
alembic upgrade head
uvicorn app.main:app --reload --port 8000

cd frontend \\\&\\\& npm install \\\&\\\& npm run dev
```

## Environment variables

|Name|Purpose|
|-|-|
|`TMS\\\_BASE\\\_URL`, `TMS\\\_API\\\_KEY`|TMS sandbox connection|
|`DATABASE\\\_URL`|PostgreSQL in production; SQLite locally|
|`OPS\\\_API\\\_KEY`|Protects the operations API routes|
|`EVAL\\\_HOOKS`|Set to `1` to enable evaluator endpoints|
|`GEMINI\\\_API\\\_KEY`, `GROQ\\\_API\\\_KEY`, `GEMINI\\\_MODEL`, `GROQ\\\_MODEL`|Optional LLM fallback configuration|
|`TMS\\\_WEBHOOK\\\_SECRET`|Authenticates incoming NDR webhooks|
|`ENABLE\\\_NDR\\\_POLLING`, `NDR\\\_POLL\\\_INTERVAL\\\_SECONDS`|Background polling configuration (polling is off by default)|
|`BRAND\\\_CONFIG`|Optional alternative brand settings file|
|`NEXT\\\_PUBLIC\\\_API\\\_URL`|Backend URL used by the frontend|

## Evaluation hooks

* `POST /api/eval/conversations` with `{"awb": "<sandbox AWB>", "tms\\\_api\\\_key": "<TMS sandbox API key>"}`
* `POST /api/eval/conversations/{id}/messages` with `{"text": "<customer message>"}`

## Tests and evaluation

```bash
python -m pytest tests
python -m scripts.evaluate\\\_samples path/to/sample\\\_conversations.jsonl
```

The offline evaluation uses a temporary database, a fake TMS, and no LLM. It scored **48.3% before tuning and 100% after tuning** on the same 300 samples. The rules were tuned on these samples, so this result does not measure accuracy on unseen messages.

## Cost per rescued shipment

`GET /api/ops/costs` estimates LLM, messaging, and human-handoff cost divided by rescued shipments. The rates are assumptions shown in the response and can be overridden through environment variables (see `app/costs.py`). "Rescued" means a confirmed fix, not a completed delivery.

## Known limitations

* Reminders are triggered by the test endpoint, not by a timer.
* Polling does not send opening messages.
* The Ops console has no filters, resolved rate, rescue percentage, or time-to-resolve metric.
* Phone numbers and emails are masked before LLM calls; names are not.
* Translations have not been reviewed by native speakers.
* Voice input requires Chrome or Edge; available voices depend on the device.

