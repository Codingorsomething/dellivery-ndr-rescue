
import json
from datetime import date

from sqlalchemy.orm import Session

from app.conversation import Action, State
from app.models import Conversation, Shipment, ShipmentEvent, utc_now
from app.tms import TMS, TMSRejected, TMSUnavailable


async def execute_confirmed_action(
    db: Session,
    conversation_id: str,
    tms: TMS,
) -> dict:
    conversation = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id)
        .with_for_update()
        .one_or_none()
    )

    if conversation is None:
        raise ValueError("Conversation not found")

    if conversation.state != State.READY_FOR_WRITE.value:
        raise ValueError("Conversation is not ready for a TMS write")

    if conversation.pending_action != Action.SCHEDULE_REATTEMPT.value:
        raise ValueError("Unsupported confirmed action")

    if not conversation.pending_details:
        raise ValueError("Confirmed delivery details are missing")

    try:
        details = json.loads(conversation.pending_details)
        delivery_date = date.fromisoformat(details["date"])
        slot = details["slot"]
    except (ValueError, TypeError, KeyError):
        raise ValueError("Invalid confirmed delivery details")

    shipment = db.get(Shipment, conversation.awb)

    if shipment is None:
        raise ValueError("Shipment not found")

    try:
        verified_shipment = await tms.reattempt_verified(
            awb=conversation.awb,
            day=delivery_date,
            slot=slot,
            conversation_id=conversation.id,
            note="Customer-confirmed delivery reattempt",
        )

    except TMSUnavailable:
        conversation.state = State.HANDOFF.value
        conversation.human_takeover = True
        conversation.outcome = "WRITE_UNVERIFIED"
        conversation.resolved_at = utc_now()

        db.add(
            ShipmentEvent(
                awb=conversation.awb,
                event_type="REATTEMPT_VERIFICATION_FAILED",
                detail="TMS write outcome could not be independently verified",
            )
        )

        db.commit()

        return {
            "status": "human_handoff",
            "outcome": "WRITE_UNVERIFIED",
            "message": "The delivery change is being checked by our operations team.",
        }

    except TMSRejected:
        conversation.state = State.HANDOFF.value
        conversation.human_takeover = True
        conversation.outcome = "WRITE_REJECTED"
        conversation.resolved_at = utc_now()

        db.add(
            ShipmentEvent(
                awb=conversation.awb,
                event_type="REATTEMPT_REJECTED",
                detail="TMS rejected the requested delivery reattempt",
            )
        )

        db.commit()

        return {
            "status": "human_handoff",
            "outcome": "WRITE_REJECTED",
            "message": "We couldn't schedule that delivery automatically. Our operations team will help.",
        }

    # Independent TMS verification succeeded.
    next_attempt = verified_shipment["next_attempt"]

    shipment.status = verified_shipment.get(
        "status",
        "REATTEMPT_SCHEDULED",
    )

    conversation.state = State.RESOLVED.value
    conversation.outcome = "REATTEMPT_SCHEDULED"
    conversation.pending_action = None
    conversation.pending_details = None
    conversation.resolved_at = utc_now()

    db.add(
        ShipmentEvent(
            awb=conversation.awb,
            event_type="REATTEMPT_SCHEDULED",
            detail=(
                f"Customer-confirmed reattempt: "
                f"{next_attempt['date']} {next_attempt['slot']}"
            ),
        )
    )

    db.commit()

    return {
        "status": "success",
        "outcome": "REATTEMPT_SCHEDULED",
        "message": (
            f"Your delivery has been scheduled for "
            f"{next_attempt['date']} during the "
            f"{next_attempt['slot']} slot."
        ),
    }
