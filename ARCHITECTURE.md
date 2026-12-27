# Dellivery NDR Rescue — Architecture

## 1. Overview

Dellivery NDR Rescue is an AI-assisted workflow for recovering failed delivery attempts. It connects a customer-facing conversation interface to a backend orchestration service and Dellivery's Transportation Management System (TMS). Customers can explain why a delivery failed and, where supported, request a corrective action. The system seeks explicit confirmation before submitting a change to the TMS.

The implementation is designed around a rules-first approach: deterministic application logic handles supported intents and actions, while an optional LLM fallback can help interpret messages that are unclear to the rules-based flow.

## 2. High-level architecture

```mermaid
flowchart LR
    TMS["Dellivery TMS<br/>NDR events and shipment data"]
    UI["Customer web app<br/>Chat and browser voice"]
    API["FastAPI backend<br/>Conversation orchestration"]
    LOGIC["Conversation and action logic<br/>Rules-first; optional LLM fallback"]
    DB[("Database<br/>Conversations and application state")]
    OPS["Operations console<br/>Monitoring and human handoff"]

    TMS <-->|"Read shipment data<br/>Write confirmed actions"| API
    UI <-->|"Customer messages"| API
    API <--> LOGIC
    API <--> DB
    OPS <-->|"Operations views and controls"| API
```

## 3. Main components

### Customer-facing web app

- Provides the customer entry point for an NDR conversation.
- Collects the shipment reference and the information needed to identify the shipment.
- Displays the agent's prompts, confirmation requests, and outcomes.
- Includes a browser-based voice interaction experience. This is a browser demo; it does not place a telephone call.

### FastAPI backend and conversation orchestration

- Receives customer messages and coordinates the conversation workflow.
- Retrieves shipment information from the TMS when required.
- Applies the supported business rules and determines the next response or action.
- Persists conversation and application state in the configured database.
- Exposes API routes used by the customer app and operations console.

### Decision and action logic

- Uses deterministic rules for supported intents and actions wherever possible.
- Uses optional Gemini or Groq LLM fallback configuration for messages that need additional interpretation.
- Validates action details before attempting a TMS write.
- Requests explicit customer confirmation before consequential changes such as rescheduling, address updates, payment-mode changes, or RTO.
- Escalates uncertain or unsuitable cases for human handling where supported.

### TMS integration

The backend communicates with the Dellivery TMS API to retrieve shipment and NDR information and to submit supported actions.

Supported action paths include:

- Delivery reattempt scheduling.
- Address correction, including pincode serviceability validation.
- Switching payment mode to prepaid.
- Requesting return-to-origin (RTO).
- Customer opt-out.

Write requests use idempotency keys to reduce the risk of duplicate operations. The integration also includes request handling for API limits and transient failures.

### Database

The backend uses a configured database to persist application data such as conversation state and operational records. Production is configured for PostgreSQL; local development can use SQLite.

### Operations console

- Provides an operations-facing view of dashboard information and conversations.
- Supports inspection of conversation details and operational context.
- Includes human takeover functionality and cost-estimation information.
- Access to protected operations routes is controlled using the `OPS_API_KEY` environment variable.

## 4. Typical NDR rescue flow

1. An NDR or shipment is made available to the application through the TMS integration.
2. The customer opens the web app and provides the requested shipment details.
3. The backend retrieves the relevant shipment information and starts or resumes a conversation.
4. The customer explains the delivery issue or requested change.
5. The decision logic interprets the request and checks whether the action is supported and valid.
6. The agent summarises the proposed action and asks the customer to confirm it.
7. After confirmation, the backend submits the corresponding write request to the TMS using an idempotency key.
8. The backend reports the result to the customer and makes the conversation available to operations.

If the request is unclear, invalid, unsupported, or requires intervention, the workflow should avoid making an unconfirmed change and route the case for appropriate handling.

## 5. Safety and reliability considerations

- **Explicit confirmation:** Consequential delivery changes are not submitted until the customer confirms the proposed action.
- **Input and business-rule validation:** Dates, delivery slots, and address details are checked against supported constraints before a write is attempted.
- **Pincode serviceability:** Address updates use the TMS pincode serviceability check.
- **Idempotency:** Idempotency keys help protect against duplicate writes when requests are retried.
- **Rate-limit and failure handling:** TMS requests account for API limits and transient errors.
- **Human oversight:** The operations console supports human visibility and takeover for cases that need intervention.
- **Protected operations access:** Operations API routes require the configured operations API key.

## 6. Configuration and deployment

The solution is split between a web frontend and a Python FastAPI backend:

- **Frontend:** Deployed on Vercel.
- **Backend:** Deployed on Render.
- **Database:** PostgreSQL in production; SQLite can be used locally.
- **TMS:** Configured through environment variables.
- **Optional LLM providers:** Gemini and Groq credentials and model settings are configurable; the core rules-based workflow does not require an LLM for every message.

Important configuration variables include:

| Variable | Purpose |
|---|---|
| `TMS_BASE_URL` | TMS API base URL |
| `TMS_API_KEY` | TMS authentication |
| `DATABASE_URL` | Database connection |
| `OPS_API_KEY` | Protects operations API routes |
| `EVAL_HOOKS` | Enables evaluator conversation endpoints when set to `1` |
| `GEMINI_API_KEY` | Optional Gemini fallback |
| `GROQ_API_KEY` | Optional Groq fallback |
| `TMS_WEBHOOK_SECRET` | Authenticates incoming TMS webhooks |
| `ENABLE_NDR_POLLING` | Controls background NDR polling |
| `NEXT_PUBLIC_API_URL` | Backend URL used by the frontend |

## 7. Scope and current limitations

This architecture describes the implemented hackathon solution and its intended integration boundaries, not a claim that every production capability is complete.

- The customer channel is a web-based chat experience rather than a fully deployed WhatsApp Business integration.
- Browser voice is a demonstration and does not dial a phone number.
- Reminder behaviour is currently triggered through a test endpoint rather than a production scheduling service.
- Background NDR polling is configurable and is disabled in the current deployment.
- Multilingual responses are included, but translations have not been reviewed by native speakers.
- A production rollout would need further monitoring, security review, load testing, operational runbooks, and validation with real customer traffic.

## 8. Production rollout considerations

Before expanding beyond a controlled pilot, Dellivery should monitor:

- Confirmed rescue rate and eventual delivery completion.
- Customer response and conversation completion rates.
- TMS write success, retry, and duplicate-write rates.
- Incorrect-action and customer-correction rates.
- Human handoff rate and time to resolution.
- Cost per confirmed rescue compared with avoided RTO costs.

A staged rollout with human oversight is recommended until action accuracy and operational reliability have been demonstrated on real traffic.
