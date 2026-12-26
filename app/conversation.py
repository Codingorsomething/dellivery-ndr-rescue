from dataclasses import dataclass
from enum import StrEnum


class State(StrEnum):
    OPEN = "OPEN"
    AWAITING_DETAILS = "AWAITING_DETAILS"
    AWAITING_CONFIRMATION = "AWAITING_CONFIRMATION"
    READY_FOR_WRITE = "READY_FOR_WRITE"
    EXECUTING = "EXECUTING"
    HANDOFF = "HANDOFF"
    RESOLVED = "RESOLVED"
    OPTED_OUT = "OPTED_OUT"


class Intent(StrEnum):
    STOP = "STOP"
    ABUSE = "ABUSE"
    OFF_TOPIC = "OFF_TOPIC"
    SLOT_REQUEST = "SLOT_REQUEST"
    ADDRESS_UPDATE = "ADDRESS_UPDATE"
    PREPAID = "PREPAID"
    REFUSAL = "REFUSAL"
    NEVER_ORDERED = "NEVER_ORDERED"
    DETAILS_PROVIDED = "DETAILS_PROVIDED"
    CONFIRM = "CONFIRM"
    DENY = "DENY"
    NO_REPLY = "NO_REPLY"
    UNKNOWN = "UNKNOWN"


class Action(StrEnum):
    NONE = "NONE"
    OPT_OUT = "OPT_OUT"
    CLOSE_POLITELY = "CLOSE_POLITELY"
    REDIRECT = "REDIRECT"
    COLLECT_SLOT = "COLLECT_SLOT"
    COLLECT_ADDRESS = "COLLECT_ADDRESS"
    VALIDATE_AND_CONFIRM = "VALIDATE_AND_CONFIRM"
    CONFIRM_PREPAID = "CONFIRM_PREPAID"
    CONFIRM_RTO = "CONFIRM_RTO"
    EXECUTE_CONFIRMED_ACTION = "EXECUTE_CONFIRMED_ACTION"
    CANCEL_PENDING = "CANCEL_PENDING"
    SEND_REMINDER = "SEND_REMINDER"
    HUMAN_HANDOFF = "HUMAN_HANDOFF"
    CLARIFY = "CLARIFY"
    SCHEDULE_REATTEMPT = "SCHEDULE_REATTEMPT"
    UPDATE_ADDRESS = "UPDATE_ADDRESS"


@dataclass(frozen=True)
class Decision:
    state: State
    action: Action
    reply: str | None
    pending_action: Action | None = None


def decide(
    state: State,
    intent: Intent,
    pending_action: Action | None = None,
    reminder_sent: bool = False,
) -> Decision:

    # STOP always takes priority.
    if intent == Intent.STOP:
        return Decision(
            State.OPTED_OUT,
            Action.OPT_OUT,
            None,
        )

    # Never continue messaging an opted-out customer.
    if state == State.OPTED_OUT:
        return Decision(State.OPTED_OUT, Action.NONE, None)

    # Resolved and handed-off conversations are terminal states.
    # Resolved, handed-off and already-confirmed conversations
# must not start another action or change state.
    if state in (State.RESOLVED, State.HANDOFF, State.READY_FOR_WRITE, State.EXECUTING):
        return Decision(state, Action.NONE, None, pending_action)

    # Abuse: politely close the conversation.
    if intent == Intent.ABUSE:
        return Decision(
            State.RESOLVED,
            Action.CLOSE_POLITELY,
            "We understand. We'll end this conversation here. Thank you.",
        )

    # No reply: one reminder, then human handoff.
    if intent == Intent.NO_REPLY:
        if not reminder_sent:
            return Decision(
                State.OPEN,
                Action.SEND_REMINDER,
                "Just checking in. Would you still like help with your delivery?",
            )

        return Decision(
            State.HANDOFF,
            Action.HUMAN_HANDOFF,
            None,
        )

    # Off-topic messages do not trigger shipment actions.
    if intent == Intent.OFF_TOPIC:
        return Decision(
            state,
            Action.REDIRECT,
            "I'm here to help with your delivery. Would you like to reschedule it?",
        )

    # Explicit confirmation is required before any write.
    if state == State.AWAITING_CONFIRMATION:

        if intent == Intent.CONFIRM and pending_action is not None:
            return Decision(
                State.READY_FOR_WRITE,
                Action.EXECUTE_CONFIRMED_ACTION,
                "Thank you. We'll process your confirmed request.",
                pending_action,
            )

        if intent == Intent.DENY:
            return Decision(
                State.OPEN,
                Action.CANCEL_PENDING,
                "No problem. We won't make that change.",
            )

        return Decision(
            State.AWAITING_CONFIRMATION,
            Action.CLARIFY,
            "Please confirm whether you'd like us to proceed.",
            pending_action,
        )

    # Collect required details before proposing an action.
    if state == State.AWAITING_DETAILS:
        if intent == Intent.DETAILS_PROVIDED:
            return Decision(
                State.AWAITING_CONFIRMATION,
                Action.VALIDATE_AND_CONFIRM,
                "Thanks. Please confirm these delivery details before we proceed.",
                pending_action,
            )

        return Decision(
            State.AWAITING_DETAILS,
            Action.CLARIFY,
            "Could you share the required delivery details?",
            pending_action,
        )

    if intent == Intent.SLOT_REQUEST:
        return Decision(
            State.AWAITING_DETAILS,
            Action.COLLECT_SLOT,
            "I can help reschedule. Would morning, afternoon or evening work, and on which eligible date?",
            Action.SCHEDULE_REATTEMPT,
        )

    if intent == Intent.ADDRESS_UPDATE:
        return Decision(
            State.AWAITING_DETAILS,
            Action.COLLECT_ADDRESS,
            "I can help correct the delivery address. Please share the corrected details.",
            Action.UPDATE_ADDRESS,
        )

    if intent == Intent.PREPAID:
        return Decision(
            State.AWAITING_CONFIRMATION,
            Action.CONFIRM_PREPAID,
            "Would you like to switch this COD shipment to online payment?",
            Action.CONFIRM_PREPAID,
        )

    if intent in (Intent.REFUSAL, Intent.NEVER_ORDERED):
        return Decision(
            State.AWAITING_CONFIRMATION,
            Action.CONFIRM_RTO,
            "Understood. Would you like us to mark this shipment as refused and return it?",
            Action.CONFIRM_RTO,
        )

    return Decision(
        State.OPEN,
        Action.CLARIFY,
        "I can help reschedule delivery, correct the address or switch to online payment. What would you prefer?",
    )