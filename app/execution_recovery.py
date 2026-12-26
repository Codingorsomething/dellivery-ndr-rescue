from sqlalchemy.orm import Session

from app.conversation import State
from app.models import Conversation, ShipmentEvent, utc_now


def recover_interrupted_executions(db: Session) -> int:
    interrupted = (
        db.query(Conversation)
        .filter(Conversation.state == State.EXECUTING.value)
        .with_for_update()
        .all()
    )

    recovered = 0

    for conversation in interrupted:
        conversation.state = State.HANDOFF.value
        conversation.human_takeover = True
        conversation.outcome = "TMS_WRITE_INTERRUPTED_VERIFY_MANUALLY"
        conversation.resolved_at = utc_now()
        conversation.execution_started_at = None

        db.add(
            ShipmentEvent(
                awb=conversation.awb,
                event_type="HUMAN_HANDOFF",
                detail=(
                    "TMS write was interrupted by backend restart. "
                    "Operations must verify the TMS shipment state "
                    "before taking further action."
                ),
            )
        )

        recovered += 1

    if recovered:
        db.commit()

    return recovered