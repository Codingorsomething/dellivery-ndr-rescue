import json

from sqlalchemy.orm import Session

from app.conversation import (
    Action,
    Decision,
    Intent,
    State,
    decide,
)
from app.models import Conversation, utc_now


def process_intent(
    db: Session,
    conversation_id: str,
    intent: Intent,
    pending_details: dict | None = None,
) -> Decision:
    conversation = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id)
        .with_for_update()
        .one_or_none()
    )

    if conversation is None:
        raise ValueError("Conversation not found")

    current_state = State(conversation.state)

    pending_action = (
        Action(conversation.pending_action)
        if conversation.pending_action
        else None
    )

    decision = decide(
        state=current_state,
        intent=intent,
        pending_action=pending_action,
        reminder_sent=conversation.reminder_sent,
    )

    # A complete delivery request goes directly to confirmation.
    active = current_state in (State.OPEN, State.AWAITING_DETAILS, State.AWAITING_CONFIRMATION)

    if (
        active
        and intent == Intent.SLOT_REQUEST
        and pending_details
        and pending_details.get("date")
        and pending_details.get("slot")
    ):
        from datetime import date

        delivery_date = date.fromisoformat(pending_details["date"])
        slot = pending_details["slot"]

        decision = Decision(
            state=State.AWAITING_CONFIRMATION,
            action=Action.VALIDATE_AND_CONFIRM,
            reply=(
                f"Please confirm: should we reattempt delivery on "
                f"{delivery_date.strftime('%d %B %Y')} "
                f"during the {slot} slot? "
                f"Reply YES to confirm or NO to cancel."
            ),
            pending_action=Action.SCHEDULE_REATTEMPT,
        )

    # A corrected address must be shown back to the customer
    # for explicit confirmation before any TMS write.
    if (
        active
        and intent == Intent.DETAILS_PROVIDED
        and pending_details
        and "pincode" in pending_details
    ):
        line1 = pending_details["line1"]
        landmark = pending_details["landmark"]
        city = pending_details["city"]
        pincode = pending_details["pincode"]

        decision = Decision(
            state=State.AWAITING_CONFIRMATION,
            action=Action.VALIDATE_AND_CONFIRM,
            reply=(
                "Please confirm your corrected delivery address:\n"
                f"{line1}\n"
                f"Landmark: {landmark}\n"
                f"City: {city}\n"
                f"Pincode: {pincode}\n\n"
                "Reply YES to confirm or NO to cancel."
            ),
            pending_action=Action.UPDATE_ADDRESS,
        )

    conversation.state = decision.state.value

    if decision.pending_action is not None:
        conversation.pending_action = decision.pending_action.value

    if pending_details is not None:
        conversation.pending_details = json.dumps(
            pending_details,
            ensure_ascii=False,
        )

    if decision.action in {
        Action.CANCEL_PENDING,
        Action.OPT_OUT,
        Action.CLOSE_POLITELY,
        Action.HUMAN_HANDOFF,
    }:
        conversation.pending_action = None
        conversation.pending_details = None

    if decision.action == Action.SEND_REMINDER:
        conversation.reminder_sent = True

    if decision.action == Action.HUMAN_HANDOFF:
        conversation.human_takeover = True

    if decision.state in {State.RESOLVED, State.OPTED_OUT}:
        conversation.resolved_at = utc_now()
        conversation.pending_details = None

    db.commit()

    return decision