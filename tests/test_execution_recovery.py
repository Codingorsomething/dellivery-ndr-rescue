import json

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base
from app.models import (
    Shipment,
    NDREvent,
    Conversation,
    ShipmentEvent,
    utc_now,
)
from app.conversation import State
from app.execution_recovery import recover_interrupted_executions


@pytest.fixture
def db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, record):
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)

    with Session() as session:
        yield session

    Base.metadata.drop_all(engine)
    engine.dispose()


def create_conversation(db, state):
    shipment = Shipment(
        awb="RECOVERY-TEST-001",
        brand="Test Brand",
        status="NDR",
        payment_mode="COD",
    )
    db.add(shipment)
    db.flush()

    ndr = NDREvent(
        event_id="RECOVERY-NDR-001",
        awb=shipment.awb,
        failure_reason="customer_unreachable",
    )
    db.add(ndr)
    db.flush()

    conversation = Conversation(
        ndr_event_id=ndr.id,
        awb=shipment.awb,
        state=state.value,
        pending_action="REATTEMPT",
        pending_details=json.dumps(
            {"date": "2026-12-28", "slot": "morning"}
        ),
        execution_started_at=utc_now()
        if state == State.EXECUTING
        else None,
    )
    db.add(conversation)
    db.commit()

    return conversation


def test_interrupted_execution_is_sent_to_human_handoff(db):
    conversation = create_conversation(db, State.EXECUTING)

    recovered = recover_interrupted_executions(db)

    db.refresh(conversation)

    assert recovered == 1
    assert conversation.state == State.HANDOFF.value
    assert conversation.human_takeover is True
    assert conversation.outcome == "TMS_WRITE_INTERRUPTED_VERIFY_MANUALLY"
    assert conversation.resolved_at is not None
    assert conversation.execution_started_at is None

    # Preserve the original action details for operations to inspect.
    assert conversation.pending_action == "REATTEMPT"
    assert json.loads(conversation.pending_details) == {
        "date": "2026-12-28",
        "slot": "morning",
    }

    events = (
        db.query(ShipmentEvent)
        .filter(
            ShipmentEvent.awb == conversation.awb,
            ShipmentEvent.event_type == "HUMAN_HANDOFF",
        )
        .all()
    )

    assert len(events) == 1
    assert "verify the TMS shipment state" in events[0].detail


def test_recovery_does_not_change_non_executing_conversations(db):
    conversation = create_conversation(db, State.READY_FOR_WRITE)

    recovered = recover_interrupted_executions(db)

    db.refresh(conversation)

    assert recovered == 0
    assert conversation.state == State.READY_FOR_WRITE.value
    assert conversation.execution_started_at is None
    assert (
        db.query(ShipmentEvent)
        .filter(ShipmentEvent.awb == conversation.awb)
        .count()
        == 0
    )


def test_recovery_is_idempotent(db):
    conversation = create_conversation(db, State.EXECUTING)

    first_recovery = recover_interrupted_executions(db)
    second_recovery = recover_interrupted_executions(db)

    db.refresh(conversation)

    assert first_recovery == 1
    assert second_recovery == 0
    assert conversation.state == State.HANDOFF.value

    event_count = (
        db.query(ShipmentEvent)
        .filter(
            ShipmentEvent.awb == conversation.awb,
            ShipmentEvent.event_type == "HUMAN_HANDOFF",
        )
        .count()
    )

    assert event_count == 1