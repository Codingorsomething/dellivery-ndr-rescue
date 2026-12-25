
import pytest

from sqlalchemy import create_engine, event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base
from app.models import Shipment, NDREvent, Conversation
from app.ingestion import ingest_ndr_record
from app.poller import poll_open_ndrs
from app.conversation import Action, Intent, State
from app.conversation_service import process_intent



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


def create_shipment(db, awb="TEST001"):
    shipment = Shipment(
        awb=awb,
        brand="Test Brand",
        status="NDR",
        payment_mode="COD",
    )
    db.add(shipment)
    db.commit()
    return shipment


def test_duplicate_ndr_event_rejected(db):
    create_shipment(db)

    first = NDREvent(
        event_id="EVENT001",
        awb="TEST001",
        failure_reason="customer_unreachable",
    )
    db.add(first)
    db.commit()

    duplicate = NDREvent(
        event_id="EVENT001",
        awb="TEST001",
        failure_reason="customer_unreachable",
    )
    db.add(duplicate)

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


def test_duplicate_conversation_for_ndr_rejected(db):
    create_shipment(db)

    ndr = NDREvent(
        event_id="EVENT002",
        awb="TEST001",
        failure_reason="address_issue",
    )
    db.add(ndr)
    db.commit()

    first = Conversation(
        ndr_event_id=ndr.id,
        awb="TEST001",
    )
    db.add(first)
    db.commit()

    duplicate = Conversation(
        ndr_event_id=ndr.id,
        awb="TEST001",
    )
    db.add(duplicate)

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


def test_ndr_cannot_reference_missing_shipment(db):
    ndr = NDREvent(
        event_id="EVENT003",
        awb="MISSING001",
        failure_reason="customer_unreachable",
    )
    db.add(ndr)

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()
def test_ingestion_is_idempotent(db):
    record = {
        "ndr_id": "NDR-INGEST-001",
        "awb": "AWB-INGEST-001",
        "brand": "Test Brand",
        "reason_code": "customer_unreachable",
        "payment_mode": "COD",
        "cod_amount": 500,
    }

    event1, conversation1, created1 = ingest_ndr_record(db, record)
    event2, conversation2, created2 = ingest_ndr_record(db, record)

    assert created1 is True
    assert created2 is False
    assert event1.id == event2.id
    assert conversation1.id == conversation2.id
    assert db.query(NDREvent).count() == 1
    assert db.query(Conversation).count() == 1


def test_distinct_ndr_events_create_distinct_conversations(db):
    first = {
        "ndr_id": "NDR-INGEST-002",
        "awb": "AWB-INGEST-002",
        "brand": "Test Brand",
        "reason_code": "customer_unreachable",
        "payment_mode": "COD",
        "cod_amount": 500,
    }

    second = {
        **first,
        "ndr_id": "NDR-INGEST-003",
        "reason_code": "address_issue",
    }

    event1, conversation1, _ = ingest_ndr_record(db, first)
    event2, conversation2, _ = ingest_ndr_record(db, second)

    assert event1.id != event2.id
    assert conversation1.id != conversation2.id
    assert conversation1.awb == conversation2.awb
    assert db.query(NDREvent).count() == 2
    assert db.query(Conversation).count() == 2
def test_poller_ingests_records_and_skips_duplicates(db):
    import asyncio

    class FakeTMS:
        async def iter_ndr(self, status="open"):
            records = [
                {
                    "ndr_id": "POLL-001",
                    "awb": "AWB-POLL-001",
                    "brand": "Test Brand",
                    "reason_code": "customer_unreachable",
                    "payment_mode": "COD",
                    "cod_amount": 500,
                },
                {
                    "ndr_id": "POLL-001",
                    "awb": "AWB-POLL-001",
                    "brand": "Test Brand",
                    "reason_code": "customer_unreachable",
                    "payment_mode": "COD",
                    "cod_amount": 500,
                },
            ]

            for record in records:
                yield record

    stats = asyncio.run(poll_open_ndrs(FakeTMS(), db))

    assert stats == {
        "received": 2,
        "created": 1,
        "duplicates": 1,
        "rejected": 0,
    }

    assert db.query(NDREvent).count() == 1
    assert db.query(Conversation).count() == 1
def create_test_conversation(db):
    record = {
        "ndr_id": "SERVICE-NDR-001",
        "awb": "SERVICE-AWB-001",
        "brand": "Test Brand",
        "reason_code": "customer_unreachable",
        "payment_mode": "COD",
        "cod_amount": 500,
    }

    _, conversation, _ = ingest_ndr_record(db, record)
    return conversation


def test_pending_action_persists_until_confirmation(db):
    conversation = create_test_conversation(db)

    first = process_intent(
        db, conversation.id, Intent.SLOT_REQUEST
    )

    assert first.pending_action == Action.SCHEDULE_REATTEMPT

    db.expire_all()

    second = process_intent(
        db, conversation.id, Intent.DETAILS_PROVIDED
    )

    assert second.state == State.AWAITING_CONFIRMATION
    assert second.pending_action == Action.SCHEDULE_REATTEMPT

    db.expire_all()

    third = process_intent(
        db, conversation.id, Intent.CONFIRM
    )

    assert third.state == State.READY_FOR_WRITE
    assert third.pending_action == Action.SCHEDULE_REATTEMPT


def test_reminder_is_sent_only_once(db):
    conversation = create_test_conversation(db)

    first = process_intent(
        db, conversation.id, Intent.NO_REPLY
    )

    assert first.action == Action.SEND_REMINDER

    db.expire_all()

    second = process_intent(
        db, conversation.id, Intent.NO_REPLY
    )

    assert second.action == Action.HUMAN_HANDOFF
    assert second.state == State.HANDOFF


def test_denial_clears_persisted_pending_action(db):
    conversation = create_test_conversation(db)

    process_intent(db, conversation.id, Intent.PREPAID)

    db.expire_all()

    result = process_intent(
        db, conversation.id, Intent.DENY
    )

    db.expire_all()
    saved = db.get(Conversation, conversation.id)

    assert result.action == Action.CANCEL_PENDING
    assert saved.pending_action is None
    assert saved.state == State.OPEN


def test_stop_persists_opt_out_state(db):
    conversation = create_test_conversation(db)

    result = process_intent(
        db, conversation.id, Intent.STOP
    )

    db.expire_all()
    saved = db.get(Conversation, conversation.id)

    assert result.action == Action.OPT_OUT
    assert saved.state == State.OPTED_OUT
    assert saved.resolved_at is not None
