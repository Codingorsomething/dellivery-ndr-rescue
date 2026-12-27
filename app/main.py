import re
import json

import asyncio
import hmac
import logging
import os
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db import SessionLocal, get_db
from app.ingestion import InvalidNDREvent, ingest_ndr_record
from app.tms import TMS, TMSRejected, TMSUnavailable
from app.worker import run_polling_worker
from app.conversation import Action, Intent, State
from app.conversation_service import process_intent
from app.action_executor import execute_confirmed_action
from app.message_understanding import detect_intent, detect_language
from app.llm_classifier import detect_intent_with_fallback
from app.delivery_details import parse_delivery_request
from app.models import Conversation, Message, Shipment, ShipmentEvent
from app.greetings import greeting_for
from app.replies import localize
from app.brand_config import all_brand_settings, brand_settings, is_allowed
from app.costs import RESCUED, cost_report, llm_calls
from app.action_executor import handoff
from app.evaluation import EvaluationSessions, use_tms, get_request_tms
from app.address_details import parse_address_details, parse_free_address
from app.execution_recovery import recover_interrupted_executions

load_dotenv()

logger = logging.getLogger(__name__)


class IntentRequest(BaseModel):
    intent: Intent


class MessageRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


@asynccontextmanager
async def lifespan(app: FastAPI):
    tms = None
    worker_task = None

    polling_enabled = os.getenv("ENABLE_NDR_POLLING", "0") == "1"
    base_url = os.getenv("TMS_BASE_URL")
    api_key = os.getenv("TMS_API_KEY")

    if polling_enabled and (not base_url or not api_key):
        raise RuntimeError("TMS configuration is incomplete")

    if base_url and api_key:
        tms = TMS(base_url, api_key)
        logger.info("TMS client initialized")

    app.state.tms = tms
    app.state.eval_sessions = EvaluationSessions()
    with SessionLocal() as recovery_db:
        recovered = recover_interrupted_executions(recovery_db)

    if recovered:
        logger.warning(
            "Recovered %s interrupted TMS executions. "
            "Manual TMS verification is required.",
            recovered,
        )

    if polling_enabled:
        interval = int(os.getenv("NDR_POLL_INTERVAL_SECONDS", "60"))

        if interval < 5:
            raise RuntimeError("Polling interval must be at least 5 seconds")

        worker_task = asyncio.create_task(
            run_polling_worker(
                tms=tms,
                session_factory=SessionLocal,
                interval=interval,
            )
        )

        logger.info("NDR polling worker started")

    try:
        yield
    finally:
        if worker_task is not None:
            worker_task.cancel()

            try:
                await worker_task
            except asyncio.CancelledError:
                pass

        if tms is not None:
            await tms.aclose()

        await app.state.eval_sessions.close_all()
        app.state.tms = None
        logger.info("Application shutdown complete")


app = FastAPI(
    title="Dellivery NDR Rescue",
    version="1.0.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "https://dellivery-ndr-rescue-one-azure.vercel.app",
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type","X-Ops-Key"],
)


@app.get("/health")
def health():
    return {"status": "healthy"}


@app.post("/api/webhooks/ndr")
def receive_ndr_webhook(
    record: dict,
    x_webhook_secret: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    expected_secret = os.getenv("TMS_WEBHOOK_SECRET")

    if not expected_secret:
        raise HTTPException(
            status_code=503,
            detail="Webhook authentication is not configured",
        )

    if not x_webhook_secret or not hmac.compare_digest(
        x_webhook_secret,
        expected_secret,
    ):
        raise HTTPException(status_code=401, detail="Unauthorized")

    try:
        event, conversation, created = ingest_ndr_record(db, record)
    except InvalidNDREvent:
        raise HTTPException(status_code=422, detail="Invalid NDR event")

    return {
        "status": "created" if created else "duplicate",
        "event_id": event.event_id,
        "conversation_id": conversation.id,
    }


@app.post("/api/conversations/{conversation_id}/intent")
def handle_conversation_intent(
    conversation_id: str,
    request: IntentRequest,
    db: Session = Depends(get_db),
):
    try:
        decision = process_intent(
            db=db,
            conversation_id=conversation_id,
            intent=request.intent,
        )
    except ValueError:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found",
        )

    return {
        "conversation_id": conversation_id,
        "state": decision.state.value,
        "action": decision.action.value,
        "reply": decision.reply,
        "pending_action": (
            decision.pending_action.value
            if decision.pending_action
            else None
        ),
    }


@app.post("/api/conversations/{conversation_id}/messages")
async def receive_customer_message(
    conversation_id: str,
    request: MessageRequest,
    db: Session = Depends(get_db),
):
    message_text = request.text.strip()

    if not message_text:
        raise HTTPException(status_code=422, detail="Message cannot be empty")

    conversation = db.get(Conversation, conversation_id)

    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")

    shipment = db.get(Shipment, conversation.awb)

    if shipment is not None and shipment.opted_out:
        conversation.state = State.OPTED_OUT.value
        conversation.pending_action = None
        conversation.pending_details = None
        conversation.resolved_at = conversation.resolved_at or __import__(
            "app.models", fromlist=["utc_now"]
        ).utc_now()
        db.commit()

        return {
            "conversation_id": conversation_id,
            "state": State.OPTED_OUT.value,
            "intent": "NONE",
            "language": conversation.language,
            "reply": None,
        }

    if conversation.state == State.OPTED_OUT.value:
        return {
            "conversation_id": conversation_id,
            "state": State.OPTED_OUT.value,
            "intent": "NONE",
            "language": conversation.language,
            "reply": None,
        }

    language = detect_language(message_text)
    # "ok", "yes" or a bare pincode must not flip the customer back to English.
    if (language == "en" and conversation.language in ("hi", "ta", "hinglish")
            and len(re.findall(r"[A-Za-z]+", message_text)) <= 2):
        language = conversation.language

    special_reply = None
    pending_details = None

# Address collection takes priority while an address update is pending.
    pending_address = (
        conversation.state == State.AWAITING_DETAILS.value
        and conversation.pending_action == Action.UPDATE_ADDRESS.value
    )

# Never send pending address messages to external LLM providers.
    if pending_address:
        intent = detect_intent(message_text)
    else:
       calls = []
       token = llm_calls.set(calls)
       try:
           intent = await detect_intent_with_fallback(message_text)
       finally:
           llm_calls.reset(token)
       for provider in calls:
           db.add(ShipmentEvent(awb=conversation.awb, event_type="LLM_CALL", detail=provider))

    override_reply = None
    typed = parse_address_details(message_text)
    free = typed or parse_free_address(message_text)
    has_digits = bool(re.search(r"\d{5}", message_text))
    closed = conversation.state not in (State.OPEN.value, State.AWAITING_DETAILS.value, State.AWAITING_CONFIRMATION.value)

    if not closed and intent not in {Intent.STOP, Intent.ABUSE, Intent.OFF_TOPIC} and (
        (pending_address and (free or has_digits)) or (intent == Intent.ADDRESS_UPDATE and has_digits)
    ):
        known = json.loads(conversation.pending_details or "{}") if pending_address else {}
        known.update(free)
        tms = get_request_tms(getattr(app.state, "tms", None))
        problem = None
        if "pincode" not in free and has_digits:
            known.pop("pincode", None)
            problem = "That pincode looks incomplete. Please send the 6-digit pincode."
        elif not all(k in known for k in ("line1", "landmark", "pincode")):
            problem = "Please send your house number and street, a nearby landmark and the 6-digit pincode."
        elif tms is None:
            problem = "Address validation is temporarily unavailable. Please try again shortly."
        else:
            try:
                check = await tms.pincode(known["pincode"])
                if not (check.get("valid") is True and check.get("serviceable") is True):
                    known.pop("pincode")
                    problem = "Sorry, we can't deliver to that pincode. Please check it and send it again."
                elif not known.get("city"):
                    shipment_data = await tms.shipment(conversation.awb)
                    known["city"] = (shipment_data.get("address") or {}).get("city", "")
            except (TMSUnavailable, TMSRejected):
                problem = "I couldn't validate that pincode right now. Please send it again shortly."
        pending_details = known
        intent = Intent.ADDRESS_UPDATE if problem else Intent.DETAILS_PROVIDED
        override_reply = problem
    elif pending_address and intent not in {Intent.STOP, Intent.ABUSE, Intent.OFF_TOPIC}:
        intent = Intent.UNKNOWN
        override_reply = "Please send your house number and street, a nearby landmark and the 6-digit pincode."

    db.add(
        Message(
            conversation_id=conversation_id,
            direction="INBOUND",
            text=message_text,
        )
    )

    conversation.language = language
    db.commit()

    slot_followup = (
    conversation.state == State.AWAITING_DETAILS.value
    and conversation.pending_action == Action.SCHEDULE_REATTEMPT.value
)

    if slot_followup:
        intent = Intent.SLOT_REQUEST

    if intent == Intent.SLOT_REQUEST:
        parsed = parse_delivery_request(message_text)

        previous = (
            json.loads(conversation.pending_details or "{}")
            if slot_followup else {}
        )

        requested_date = (
            parsed.delivery_date.isoformat()
            if parsed.delivery_date else previous.get("date")
        )
        requested_slot = parsed.slot or previous.get("slot")

        if requested_date and requested_slot:
            combined = parse_delivery_request(
                f"{requested_date} {requested_slot}"
            )

            if combined.valid:
                pending_details = {
                    "date": combined.delivery_date.isoformat(),
                    "slot": combined.slot,
                }

            elif combined.reason == "sunday_not_available":
                pending_details = {
                    "date": combined.suggested_date.isoformat(),
                    "slot": combined.slot,
                }
                special_reply = "Sunday delivery isn't available. "

            elif combined.reason == "date_out_of_range":
                pending_details = previous
                special_reply = (
                    "We can schedule delivery only within the next 3 days. "
                    "Please choose another date."
                )

            else:
                pending_details = previous
                special_reply = "That date doesn't look valid. Please try again."

        else:
            pending_details = {}
            if requested_date:
                pending_details["date"] = requested_date
            if requested_slot:
                pending_details["slot"] = requested_slot

            if not requested_slot:
                special_reply = (
                    "Which delivery slot would you prefer: "
                    "morning, afternoon or evening?"
                )
            else:
                special_reply = (
                    "Which eligible date would you prefer? "
                    "Please choose today or a date within the next 3 days."
                )

    shipment_row = db.get(Shipment, conversation.awb)
    brand = shipment_row.brand if shipment_row else None
    if conversation.state not in (State.RESOLVED.value, State.HANDOFF.value, State.OPTED_OUT.value) and not is_allowed(brand, intent):
        result = handoff(db, conversation, "ACTION_NOT_ALLOWED", "HUMAN_HANDOFF",
                         "Request not enabled for this brand",
                         "Our team will help you with this request.")
        result["message"] = localize(result["message"], language)
        db.add(Message(conversation_id=conversation_id, direction="OUTBOUND", text=result["message"]))
        db.commit()
        return {"conversation_id": conversation_id, "intent": intent.value, "state": conversation.state,
                "action": Action.HUMAN_HANDOFF.value, "reply": result["message"],
                "pending_action": None, "outcome": result["outcome"]}

    try:
        decision = process_intent(
            db=db,
            conversation_id=conversation_id,
            intent=intent,
            pending_details=pending_details,
        )
    except ValueError:
        db.rollback()
        raise HTTPException(status_code=404, detail="Conversation not found")

    if decision.action == Action.OPT_OUT:
        shipment = db.get(Shipment, conversation.awb)

        if shipment is not None:
            shipment.opted_out = True

            related_conversations = (
                db.query(Conversation)
                .filter(Conversation.awb == conversation.awb)
                .all()
            )

            for related in related_conversations:
                related.state = State.OPTED_OUT.value
                related.pending_action = None
                related.pending_details = None
                related.resolved_at = related.resolved_at or __import__(
                    "app.models", fromlist=["utc_now"]
                ).utc_now()

            db.commit()

            tms = get_request_tms(getattr(app.state, "tms", None))

            if tms is not None:
                try:
                    await tms.opt_out(
                        awb=conversation.awb,
                        conversation_id=conversation_id,
                    )
                except (TMSUnavailable, TMSRejected):
                    conversation.human_takeover = True
                    conversation.outcome = "OPT_OUT_TMS_SYNC_PENDING"
                    db.commit()
            else:
                conversation.human_takeover = True
                conversation.outcome = "OPT_OUT_TMS_SYNC_PENDING"
                db.commit()

    reply = override_reply or decision.reply

    if special_reply:
        reply = special_reply + (reply or "")

    # A customer confirmation must trigger the real TMS write.
    if decision.action == Action.EXECUTE_CONFIRMED_ACTION:
        tms = get_request_tms(getattr(app.state, "tms", None))

        if tms is None:
            raise HTTPException(
                status_code=503,
                detail="Delivery scheduling is temporarily unavailable",
            )

        result = await execute_confirmed_action(
            db=db,
            conversation_id=conversation_id,
            tms=tms,
        )

        reply = result["message"]

    reply = localize(reply, language)

    if reply:
        db.add(
            Message(
                conversation_id=conversation_id,
                direction="OUTBOUND",
                text=reply,
            )
        )
        db.commit()

    # Reload because the executor may have changed the conversation state.
    db.refresh(conversation)

    return {
        "conversation_id": conversation_id,
        "intent": intent.value,
        "language": language,
        "state": conversation.state,
        "action": decision.action.value,
        "reply": reply,
        "pending_action": conversation.pending_action,
        "outcome": conversation.outcome,
    }

class EvalStartRequest(BaseModel):
    awb: str = Field(min_length=1, max_length=100)
    tms_api_key: str = Field(min_length=1)


def ensure_eval_enabled():
    if os.getenv("EVAL_HOOKS", "0") != "1":
        raise HTTPException(status_code=404, detail="Not found")


@app.post(
    "/api/eval/conversations",
    include_in_schema=os.getenv("EVAL_HOOKS", "0") == "1",
)
async def start_evaluation_conversation(
    request: EvalStartRequest,
    db: Session = Depends(get_db),
):
    ensure_eval_enabled()

    base_url = os.getenv("TMS_BASE_URL")
    if not base_url:
        raise HTTPException(
            status_code=503,
            detail="TMS configuration is unavailable",
        )

    tms = TMS(base_url, request.tms_api_key)

    try:
        ndr_response = await tms.ndr(request.awb)

        records = ndr_response.get("data", [])
        if not isinstance(records, list):
            raise HTTPException(
                status_code=502,
                detail="Invalid NDR response from TMS",
            )

        matching_records = [
            record
            for record in records
            if isinstance(record, dict)
            and record.get("awb") == request.awb
        ]

        if not matching_records:
            raise HTTPException(
                status_code=404,
                detail="NDR record not found",
            )

        if len(matching_records) != 1:
            raise HTTPException(
                status_code=502,
                detail="Ambiguous NDR response",
            )

        record = matching_records[0]

        event, conversation, created = ingest_ndr_record(db, record)

        existing_message = (
            db.query(Message)
            .filter(
                Message.conversation_id == conversation.id,
                Message.direction == "OUTBOUND",
            )
            .first()
        )

        if existing_message is None:
            greeting = greeting_for(
                record.get("reason_code") or record.get("failure_reason"),
                (record.get("customer") or {}).get("preferred_language"),
                brand_settings(db.get(Shipment, conversation.awb).brand),
            )

            db.add(
                Message(
                    conversation_id=conversation.id,
                    direction="OUTBOUND",
                    text=greeting,
                )
            )
            db.commit()
            messages = [{"text": greeting}]
        else:
            messages = [{"text": existing_message.text}]

        await app.state.eval_sessions.register(
            conversation.id,
            tms,
        )

        return {
            "conversation_id": conversation.id,
            "messages": messages,
        }

    except HTTPException:
        await tms.aclose()
        raise
    except (TMSUnavailable, TMSRejected):
        await tms.aclose()
        raise HTTPException(
            status_code=502,
            detail="Unable to retrieve NDR from TMS",
        )
    except InvalidNDREvent:
        await tms.aclose()
        raise HTTPException(
            status_code=422,
            detail="Invalid NDR record",
        )
    except Exception:
        await tms.aclose()
        logger.exception("Evaluation conversation creation failed")
        raise HTTPException(
            status_code=500,
            detail="Unable to start evaluation conversation",
        )


@app.post(
    "/api/eval/conversations/{conversation_id}/messages",
    include_in_schema=os.getenv("EVAL_HOOKS", "0") == "1",
)
async def send_evaluation_message(
    conversation_id: str,
    request: MessageRequest,
    db: Session = Depends(get_db),
):
    ensure_eval_enabled()

    tms = await app.state.eval_sessions.get(conversation_id)

    if tms is None:
        raise HTTPException(
            status_code=404,
            detail="Evaluation session not found or expired",
        )

    with use_tms(tms):
        result = await receive_customer_message(
            conversation_id=conversation_id,
            request=request,
            db=db,
        )

    messages = (
        [{"text": result["reply"]}]
        if result.get("reply")
        else []
    )

    return {"messages": messages}

@app.post("/api/eval/conversations/{conversation_id}/no-reply-timeout")
async def evaluation_no_reply_timeout(
    conversation_id: str,
    db: Session = Depends(get_db),
):
    import os

    from app.conversation import Action, Intent, State
    from app.conversation_service import process_intent
    from app.models import Conversation, Message, Shipment, ShipmentEvent, utc_now

    if os.getenv("EVAL_HOOKS") != "1":
        raise HTTPException(status_code=404, detail="Not found")

    conversation = db.get(Conversation, conversation_id)

    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")

    shipment = db.get(Shipment, conversation.awb)

    # Never message a customer who has opted out.
    if (
        conversation.state == State.OPTED_OUT.value
        or (shipment is not None and shipment.opted_out)
    ):
        conversation.state = State.OPTED_OUT.value
        conversation.pending_action = None
        conversation.pending_details = None
        conversation.resolved_at = conversation.resolved_at or utc_now()
        db.commit()

        return {
            "conversation_id": conversation_id,
            "state": State.OPTED_OUT.value,
            "action": Action.OPT_OUT.value,
            "messages": [],
            "human_takeover": conversation.human_takeover,
        }

    decision = process_intent(
        db=db,
        conversation_id=conversation_id,
        intent=Intent.NO_REPLY,
    )

    messages = []

    # First timeout: send the one permitted reminder.
    if decision.action == Action.SEND_REMINDER and decision.reply:
        db.add(
            Message(
                conversation_id=conversation_id,
                direction="OUTBOUND",
                text=decision.reply,
            )
        )
        messages.append({"text": decision.reply})
        db.commit()

    # Second timeout: stop automated messaging and hand over to ops.
    elif decision.action == Action.HUMAN_HANDOFF:
        conversation.outcome = "NO_REPLY_HANDOFF"

        db.add(
            ShipmentEvent(
                awb=conversation.awb,
                event_type="HUMAN_HANDOFF",
                detail="Customer did not respond after the one permitted reminder.",
            )
        )
        db.commit()

    db.refresh(conversation)

    return {
        "conversation_id": conversation_id,
        "state": conversation.state,
        "action": decision.action.value,
        "messages": messages,
        "reminder_sent": conversation.reminder_sent,
        "human_takeover": conversation.human_takeover,
        "outcome": conversation.outcome,
    }

@app.post("/api/customer/conversations")
async def start_customer_conversation(
    payload: dict,
    db: Session = Depends(get_db),
):
    from app.ingestion import ingest_ndr_record
    from app.models import Message
    from app.tms import TMSUnavailable, TMSRejected

    awb = str(payload.get("awb", "")).strip().upper()
    pincode = str(payload.get("pincode", "")).strip()

    if not awb or len(pincode) != 6 or not pincode.isdigit():
        raise HTTPException(status_code=422, detail="Valid AWB and 6-digit pincode are required")

    tms = get_request_tms(getattr(app.state, "tms", None))

    if tms is None:
        raise HTTPException(status_code=503, detail="Delivery support is temporarily unavailable")

    try:
        shipment = await tms.shipment(awb)

        address = shipment.get("address") or {}
        actual_pincode = str(address.get("pincode", "")).strip()

        if not actual_pincode or actual_pincode != pincode:
            raise HTTPException(status_code=404, detail="We couldn't verify this delivery. Please check your details.")

        ndr_response = await tms.ndr(awb)
        records = ndr_response.get("data", [])

        if not isinstance(records, list) or not records:
            raise HTTPException(status_code=404, detail="No open delivery issue was found for this AWB.")

        record = next(
            (
                item for item in records
                if str(item.get("awb", "")).strip().upper() == awb
            ),
            None,
        )

        if record is None:
            raise HTTPException(status_code=404, detail="No matching delivery issue was found.")

        event, conversation, created = ingest_ndr_record(db, record)

        existing_messages = (
            db.query(Message)
            .filter(Message.conversation_id == conversation.id)
            .count()
        )

        greeting = (
            "Hi! Welcome to Dellivery delivery support. "
            "I'm here to help you get your delivery back on track. "
            "Would you like to reschedule, correct your address, "
            "or switch to online payment?"
        )

        if existing_messages == 0:
            db.add(
                Message(
                    conversation_id=conversation.id,
                    direction="OUTBOUND",
                    text=greeting,
                )
            )
            db.commit()

        return {
            "conversation_id": conversation.id,
            "state": conversation.state,
            "messages": [
                {"text": greeting}
            ] if existing_messages == 0 else [],
        }

    except HTTPException:
        raise
    except (TMSUnavailable, TMSRejected):
        db.rollback()
        raise HTTPException(
            status_code=503,
            detail="We couldn't reach the delivery system. Please try again shortly.",
        )

def verify_ops_key(x_ops_key: str | None = Header(default=None)):
    expected = os.getenv("OPS_API_KEY")

    if not expected:
        raise HTTPException(
            status_code=503,
            detail="Operations API is not configured",
        )

    if not x_ops_key or not hmac.compare_digest(x_ops_key, expected):
        raise HTTPException(status_code=401, detail="Unauthorized")


@app.get("/api/ops/dashboard")
def get_ops_dashboard(
    _: None = Depends(verify_ops_key),
    db: Session = Depends(get_db),
):
    total = db.query(Conversation).count()

    open_cases = db.query(Conversation).filter(
        Conversation.state == State.OPEN.value
    ).count()

    unresolved = db.query(Conversation).filter(
        Conversation.state.notin_([
            State.RESOLVED.value,
            State.HANDOFF.value,
            State.OPTED_OUT.value,
        ])
    ).count()

    handoffs = db.query(Conversation).filter(
        Conversation.human_takeover.is_(True)
    ).count()

    rescued = db.query(Conversation).filter(
        Conversation.outcome.in_([
            "REATTEMPT_SCHEDULED",
            "ADDRESS_UPDATED",
            "PREPAID_PENDING",
        ])
    ).count()

    rto = db.query(Conversation).filter(
        Conversation.outcome == "RTO_CONFIRMED"
    ).count()

    return {
        "total_conversations": total,
        "open_cases": open_cases,
        "unresolved_cases": unresolved,
        "human_handoffs": handoffs,
        "rescued_shipments": rescued,
        "confirmed_rto": rto,
    }


@app.get("/api/ops/brands")
def get_ops_brands(_: None = Depends(verify_ops_key)):
    return all_brand_settings()


@app.get("/api/ops/costs")
def get_ops_costs(
    _: None = Depends(verify_ops_key),
    db: Session = Depends(get_db),
):
    return cost_report(
        calls=db.query(ShipmentEvent).filter(ShipmentEvent.event_type == "LLM_CALL").count(),
        outbound=db.query(Message).filter(Message.direction == "OUTBOUND").count(),
        handoffs=db.query(Conversation).filter(Conversation.human_takeover.is_(True)).count(),
        rescued=db.query(Conversation).filter(Conversation.outcome.in_(RESCUED)).count(),
    )


@app.get("/api/ops/conversations")
def get_ops_conversations(
    _: None = Depends(verify_ops_key),
    db: Session = Depends(get_db),
    awb: str | None = None,
):
    query = db.query(Conversation)

    if awb:
        query = query.filter(Conversation.awb == awb.strip())

    conversations = (
        query
        .order_by(Conversation.started_at.desc())
        .limit(100)
        .all()
    )

    return {
        "conversations": [
            {
                "id": conversation.id,
                "awb": conversation.awb,
                "brand": conversation.shipment.brand,
                "language": conversation.language,
                "state": conversation.state,
                "outcome": conversation.outcome,
                "human_takeover": conversation.human_takeover,
                "pending_action": conversation.pending_action,
                "pending_details": conversation.pending_details,
                "started_at": conversation.started_at.isoformat(),
                "resolved_at": (
                    conversation.resolved_at.isoformat()
                    if conversation.resolved_at else None
                ),
            }
            for conversation in conversations
        ]
    }

@app.get("/api/ops/conversations/{conversation_id}/messages")
def get_ops_messages(
    conversation_id: str,
    _: None = Depends(verify_ops_key),
    db: Session = Depends(get_db),
):
    rows = db.query(Message).filter(
        Message.conversation_id == conversation_id
    ).order_by(Message.created_at).all()
    return [{"direction": m.direction, "text": m.text} for m in rows]


@app.post("/api/ops/conversations/{conversation_id}/call")
def log_voice_call(
    conversation_id: str,
    _: None = Depends(verify_ops_key),
    db: Session = Depends(get_db),
):
    conversation = db.get(Conversation, conversation_id)
    if conversation is None or conversation.state == State.OPTED_OUT.value:
        raise HTTPException(status_code=409, detail="This customer cannot be called")
    db.add(ShipmentEvent(awb=conversation.awb, event_type="VOICE_CALL",
                         detail="Browser voice call started"))
    db.commit()
    return {"status": "started"}


@app.post("/api/ops/conversations/{conversation_id}/takeover")
def takeover_conversation(
    conversation_id: str,
    _: None = Depends(verify_ops_key),
    db: Session = Depends(get_db),
):
    conversation = db.query(Conversation).filter(
        Conversation.id == conversation_id
    ).with_for_update().one_or_none()

    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")

    if conversation.state == State.RESOLVED.value:
        raise HTTPException(
            status_code=409,
            detail="Resolved conversations cannot be taken over",
        )

    if conversation.human_takeover:
        return {
            "status": "already_taken_over",
            "conversation_id": conversation.id,
        }

    conversation.human_takeover = True
    conversation.state = State.HANDOFF.value
    conversation.outcome = "OPS_TAKEOVER"

    db.add(
        ShipmentEvent(
            awb=conversation.awb,
            event_type="HUMAN_HANDOFF",
            detail="Operations team manually took over the conversation",
        )
    )

    db.commit()

    return {
        "status": "success",
        "conversation_id": conversation.id,
        "state": conversation.state,
    }
