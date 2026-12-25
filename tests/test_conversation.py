from app.conversation import decide, State, Intent, Action


def test_stop_always_opts_out():
    result = decide(State.OPEN, Intent.STOP)
    assert result.state == State.OPTED_OUT
    assert result.action == Action.OPT_OUT
    assert result.reply is None


def test_opted_out_conversation_ignores_messages():
    result = decide(State.OPTED_OUT, Intent.SLOT_REQUEST)
    assert result.state == State.OPTED_OUT
    assert result.action == Action.NONE


def test_confirmation_required_before_write():
    result = decide(State.AWAITING_CONFIRMATION, Intent.CONFIRM, Action.CONFIRM_PREPAID)
    assert result.state == State.READY_FOR_WRITE
    assert result.action == Action.EXECUTE_CONFIRMED_ACTION
    assert result.pending_action == Action.CONFIRM_PREPAID


def test_denial_cancels_pending_action():
    result = decide(State.AWAITING_CONFIRMATION, Intent.DENY, Action.CONFIRM_PREPAID)
    assert result.state == State.OPEN
    assert result.action == Action.CANCEL_PENDING


def test_only_one_reminder():
    first = decide(State.OPEN, Intent.NO_REPLY, reminder_sent=False)
    second = decide(State.OPEN, Intent.NO_REPLY, reminder_sent=True)

    assert first.action == Action.SEND_REMINDER
    assert second.action == Action.HUMAN_HANDOFF


def test_abuse_closes_conversation():
    result = decide(State.OPEN, Intent.ABUSE)
    assert result.state == State.RESOLVED
    assert result.action == Action.CLOSE_POLITELY


def test_refusal_requires_confirmation():
    result = decide(State.OPEN, Intent.REFUSAL)
    assert result.state == State.AWAITING_CONFIRMATION
    assert result.action == Action.CONFIRM_RTO


def test_slot_request_collects_details():
    result = decide(State.OPEN, Intent.SLOT_REQUEST)
    assert result.state == State.AWAITING_DETAILS
    assert result.action == Action.COLLECT_SLOT


def test_resolved_conversation_cannot_be_reopened():
    result = decide(State.RESOLVED, Intent.CONFIRM)
    assert result.state == State.RESOLVED
    assert result.action == Action.NONE
    assert result.reply is None


def test_handoff_conversation_is_terminal():
    result = decide(State.HANDOFF, Intent.SLOT_REQUEST)
    assert result.state == State.HANDOFF
    assert result.action == Action.NONE
    assert result.reply is None
