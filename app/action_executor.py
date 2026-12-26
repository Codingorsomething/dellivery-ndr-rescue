import json
from datetime import date

from sqlalchemy.orm import Session

from app.conversation import Action, State
from app.models import Conversation, Shipment, ShipmentEvent, utc_now
from app.tms import TMS, TMSRejected, TMSUnavailable


def handoff(db, conversation, outcome, event_type, detail, message):
    conversation.state = State.HANDOFF.value
    conversation.human_takeover = True
    conversation.outcome = outcome
    conversation.resolved_at = utc_now()
    conversation.execution_started_at = None

    db.add(
        ShipmentEvent(
            awb=conversation.awb,
            event_type=event_type,
            detail=detail,
        )
    )
    db.commit()

    return {
        "status": "human_handoff",
        "outcome": outcome,
        "message": message,
    }


def finish_success(db, conversation, shipment, outcome, event_type, detail, message):
    conversation.state = State.RESOLVED.value
    conversation.outcome = outcome
    conversation.pending_action = None
    conversation.pending_details = None
    conversation.resolved_at = utc_now()
    conversation.execution_started_at = None

    if shipment is not None:
        db.add(shipment)

    db.add(
        ShipmentEvent(
            awb=conversation.awb,
            event_type=event_type,
            detail=detail,
        )
    )
    db.commit()

    return {
        "status": "success",
        "outcome": outcome,
        "message": message,
    }


async def execute_confirmed_action(
    db: Session,
    conversation_id: str,
    tms: TMS,
) -> dict:
    conversation = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id)
        .one_or_none()
    )

    if conversation is None:
        raise ValueError("Conversation not found")

    if conversation.state == State.EXECUTING.value:
        return {
            "status": "already_processing",
            "message": "This action is already being processed.",
        }

    if conversation.state != State.READY_FOR_WRITE.value:
        raise ValueError("Conversation is not ready for a TMS write")
    if not conversation.pending_action:
        raise ValueError("Unsupported confirmed action")

    shipment = db.get(Shipment, conversation.awb)

    if shipment is None:
        raise ValueError("Shipment not found")

    try:
        details = json.loads(conversation.pending_details or "{}")
        if not isinstance(details, dict):
            raise ValueError
    except (ValueError, TypeError):
        raise ValueError("Invalid confirmed action details")

    action = conversation.pending_action

    claimed = (
        db.query(Conversation)
        .filter(
            Conversation.id == conversation_id,
            Conversation.state == State.READY_FOR_WRITE.value,
        )
        .update(
            {
                Conversation.state: State.EXECUTING.value,
                Conversation.execution_started_at: utc_now(),
            },
            synchronize_session=False,
        )
    )

    db.commit()

    if claimed != 1:
        return {
            "status": "already_processing",
            "message": "This action is already being processed.",
        }

    db.expire_all()
    conversation = db.query(Conversation).filter(
        Conversation.id == conversation_id
    ).one()
    shipment = db.get(Shipment, conversation.awb)
    # 1. Schedule a delivery reattempt.
    if action == Action.SCHEDULE_REATTEMPT.value:
        try:
            delivery_date = date.fromisoformat(details["date"])
            slot = details["slot"]
        except (ValueError, TypeError, KeyError):
            raise ValueError("Invalid confirmed delivery details")

        try:
            verified = await tms.reattempt_verified(
                awb=conversation.awb,
                day=delivery_date,
                slot=slot,
                conversation_id=conversation.id,
                note="Customer-confirmed delivery reattempt",
            )
        except TMSRejected:
            return handoff(
                db, conversation,
                "WRITE_REJECTED",
                "REATTEMPT_REJECTED",
                "TMS rejected the requested delivery reattempt",
                "We couldn't schedule that delivery automatically. Our operations team will help.",
            )
        except TMSUnavailable as exc:
            return handoff(
                db, conversation,
                "WRITE_UNVERIFIED",
                "REATTEMPT_VERIFICATION_FAILED",
                "TMS reattempt outcome could not be independently verified",
                "The delivery change is being checked by our operations team.",
            )

        next_attempt = verified["next_attempt"]
        shipment.status = verified.get("status", "REATTEMPT_SCHEDULED")

        return finish_success(
            db, conversation, shipment,
            "REATTEMPT_SCHEDULED",
            "REATTEMPT_SCHEDULED",
            f"Customer-confirmed reattempt: {next_attempt['date']} {next_attempt['slot']}",
            f"Your delivery has been scheduled for {next_attempt['date']} during the {next_attempt['slot']} slot.",
        )

    # 2. Correct the delivery address.
    if action == Action.UPDATE_ADDRESS.value:
        required = ("line1", "landmark", "city", "pincode")

        if any(
            not isinstance(details.get(key), str) or not details[key].strip()
            for key in required
        ):
            raise ValueError("Complete address details are required")

        address = {key: details[key].strip() for key in required}

        try:
            await tms.address(
                awb=conversation.awb,
                line1=address["line1"],
                landmark=address["landmark"],
                city=address["city"],
                pincode=address["pincode"],
                conversation_id=conversation.id,
            )
        except TMSRejected:
            return handoff(
                db, conversation,
                "ADDRESS_REJECTED",
                "ADDRESS_UPDATE_REJECTED",
                "TMS rejected the address update",
                "We couldn't update that address automatically. Our operations team will help.",
            )
        except TMSUnavailable:
            # The write response may have been lost. Verify before deciding.
            pass

        try:
            verified = await tms.shipment(conversation.awb)
        except (TMSUnavailable, TMSRejected):
            return handoff(
                db, conversation,
                "ADDRESS_UNVERIFIED",
                "ADDRESS_UPDATE_UNVERIFIED",
                "Address update could not be independently verified",
                "Your address update is being checked by our operations team.",
            )

        actual = verified.get("address") or {}

        if any(actual.get(key) != value for key, value in address.items()):
            return handoff(
                db, conversation,
                "ADDRESS_UNVERIFIED",
                "ADDRESS_UPDATE_UNVERIFIED",
                "TMS address did not match the customer-confirmed address",
                "Your address update is being checked by our operations team.",
            )

        return finish_success(
            db, conversation, shipment,
            "ADDRESS_UPDATED",
            "ADDRESS_UPDATED",
            "Customer-confirmed address update verified in TMS",
            "Your delivery address has been updated successfully.",
        )

    # 3. Switch COD to prepaid.
    if action == Action.CONFIRM_PREPAID.value:
        try:
            await tms.prepaid(
                awb=conversation.awb,
                conversation_id=conversation.id,
            )
        except TMSRejected:
            return handoff(
                db, conversation,
                "PREPAID_REJECTED",
                "PREPAID_SWITCH_REJECTED",
                "TMS rejected the prepaid conversion",
                "We couldn't switch the payment mode automatically. Our operations team will help.",
            )
        except TMSUnavailable:
            pass

        try:
            verified = await tms.shipment(conversation.awb)
        except (TMSUnavailable, TMSRejected):
            return handoff(
                db, conversation,
                "PREPAID_UNVERIFIED",
                "PREPAID_SWITCH_UNVERIFIED",
                "Prepaid conversion could not be independently verified",
                "Your payment-mode change is being checked by our operations team.",
            )

        if verified.get("payment_mode") not in ("PREPAID_PENDING", "PREPAID"):
            return handoff(
                db, conversation,
                "PREPAID_UNVERIFIED",
                "PREPAID_SWITCH_UNVERIFIED",
                "TMS payment mode did not confirm prepaid conversion",
                "Your payment-mode change is being checked by our operations team.",
            )

        shipment.payment_mode = verified["payment_mode"]

        return finish_success(
            db, conversation, shipment,
            "PREPAID_PENDING",
            "PREPAID_SWITCHED",
            "Customer-confirmed prepaid conversion verified in TMS",
            "We've switched your order to online payment. Please complete payment using the link sent by the delivery system. Your order is not marked as paid yet.",
        )

    # 4. Confirm return to origin.
    if action == Action.CONFIRM_RTO.value:
        reason = details.get(
            "reason",
            "Customer confirmed return to origin",
        )

        try:
            await tms.rto(
                awb=conversation.awb,
                reason=reason,
                conversation_id=conversation.id,
            )
        except TMSRejected:
            return handoff(
                db, conversation,
                "RTO_REJECTED",
                "RTO_REQUEST_REJECTED",
                "TMS rejected the RTO request",
                "We couldn't process that request automatically. Our operations team will help.",
            )
        except TMSUnavailable:
            pass

        try:
            verified = await tms.shipment(conversation.awb)
        except (TMSUnavailable, TMSRejected):
            return handoff(
                db, conversation,
                "RTO_UNVERIFIED",
                "RTO_REQUEST_UNVERIFIED",
                "RTO outcome could not be independently verified",
                "Your request is being checked by our operations team.",
            )

        if verified.get("status") != "RTO_CONFIRMED":
            return handoff(
                db, conversation,
                "RTO_UNVERIFIED",
                "RTO_REQUEST_UNVERIFIED",
                "TMS did not confirm the RTO status",
                "Your request is being checked by our operations team.",
            )

        shipment.status = "RTO_CONFIRMED"

        return finish_success(
            db, conversation, shipment,
            "RTO_CONFIRMED",
            "RTO_CONFIRMED",
            "Customer-confirmed RTO verified in TMS",
            "Your request has been processed. The shipment will be returned to the sender.",
        )

    raise ValueError("Unsupported confirmed action")