import asyncio
import json
from datetime import date

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base
from app.models import Shipment, NDREvent, Conversation
from app.conversation import Action, State
from app.action_executor import execute_confirmed_action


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


def create_ready_conversation(db, action, details=None):
    shipment = Shipment(
        awb="TEST-AWB-001",
        brand="Test Brand",
        status="NDR",
        payment_mode="COD",
    )
    db.add(shipment)
    db.flush()

    ndr = NDREvent(
        event_id="TEST-NDR-001",
        awb=shipment.awb,
        failure_reason="customer_unreachable",
    )
    db.add(ndr)
    db.flush()

    conversation = Conversation(
        ndr_event_id=ndr.id,
        awb=shipment.awb,
        state=State.READY_FOR_WRITE.value,
        pending_action=action.value,
        pending_details=json.dumps(details) if details is not None else None,
    )
    db.add(conversation)
    db.commit()

    return conversation


class FakeTMS:
    def __init__(self):
        self.calls = []

    async def reattempt_verified(
        self, awb, day, slot, conversation_id, note=""
    ):
        self.calls.append(("reattempt", awb, day, slot))
        return {
            "status": "REATTEMPT_SCHEDULED",
            "next_attempt": {
                "date": day.isoformat(),
                "slot": slot,
            },
        }

    async def address(
        self, awb, line1, landmark, city, pincode, conversation_id
    ):
        self.calls.append(
            ("address", awb, line1, landmark, city, pincode)
        )
        return {"ok": True}

    async def prepaid(self, awb, conversation_id):
        self.calls.append(("prepaid", awb))
        return {"ok": True}

    async def rto(self, awb, reason, conversation_id):
        self.calls.append(("rto", awb, reason))
        return {"ok": True}

    async def shipment(self, awb):
        self.calls.append(("shipment", awb))

        if any(call[0] == "address" for call in self.calls):
            return {
                "awb": awb,
                "status": "NDR",
                "payment_mode": "COD",
                "address": {
                    "line1": "12 Test Street",
                    "landmark": "Near Test Park",
                    "city": "Bengaluru",
                    "pincode": "560001",
                },
            }

        if any(call[0] == "prepaid" for call in self.calls):
            return {
                "awb": awb,
                "status": "NDR",
                "payment_mode": "PREPAID_PENDING",
            }

        if any(call[0] == "rto" for call in self.calls):
            return {
                "awb": awb,
                "status": "RTO_CONFIRMED",
                "payment_mode": "COD",
            }

        return {"awb": awb}


def test_confirmed_reattempt_is_executed_and_saved(db):
    conversation = create_ready_conversation(
        db,
        Action.SCHEDULE_REATTEMPT,
        {
            "date": "2026-12-26",
            "slot": "evening",
        },
    )
    tms = FakeTMS()

    result = asyncio.run(
        execute_confirmed_action(db, conversation.id, tms)
    )

    db.expire_all()
    saved = db.get(Conversation, conversation.id)

    assert result["status"] == "success"
    assert result["outcome"] == "REATTEMPT_SCHEDULED"
    assert saved.state == State.RESOLVED.value
    assert saved.pending_action is None
    assert tms.calls[0][0] == "reattempt"


def test_confirmed_address_update_is_executed_and_verified(db):
    conversation = create_ready_conversation(
        db,
        Action.UPDATE_ADDRESS,
        {
            "line1": "12 Test Street",
            "landmark": "Near Test Park",
            "city": "Bengaluru",
            "pincode": "560001",
        },
    )
    tms = FakeTMS()

    result = asyncio.run(
        execute_confirmed_action(db, conversation.id, tms)
    )

    db.expire_all()
    saved = db.get(Conversation, conversation.id)

    assert result["status"] == "success"
    assert result["outcome"] == "ADDRESS_UPDATED"
    assert saved.state == State.RESOLVED.value
    assert tms.calls[0][0] == "address"
    assert ("shipment", conversation.awb) in tms.calls


def test_confirmed_prepaid_conversion_is_executed_and_verified(db):
    conversation = create_ready_conversation(
        db,
        Action.CONFIRM_PREPAID,
    )
    tms = FakeTMS()

    result = asyncio.run(
        execute_confirmed_action(db, conversation.id, tms)
    )

    db.expire_all()
    saved = db.get(Conversation, conversation.id)

    assert result["status"] == "success"
    assert result["outcome"] == "PREPAID_PENDING"
    assert saved.state == State.RESOLVED.value
    assert tms.calls[0] == ("prepaid", conversation.awb)
    assert ("shipment", conversation.awb) in tms.calls


def test_confirmed_rto_is_executed_and_verified(db):
    conversation = create_ready_conversation(
        db,
        Action.CONFIRM_RTO,
    )
    tms = FakeTMS()

    result = asyncio.run(
        execute_confirmed_action(db, conversation.id, tms)
    )

    db.expire_all()
    saved = db.get(Conversation, conversation.id)

    assert result["status"] == "success"
    assert result["outcome"] == "RTO_CONFIRMED"
    assert saved.state == State.RESOLVED.value
    assert tms.calls[0][0] == "rto"
    assert ("shipment", conversation.awb) in tms.calls


def test_executor_rejects_unconfirmed_conversation(db):
    conversation = create_ready_conversation(
        db,
        Action.SCHEDULE_REATTEMPT,
        {
            "date": "2026-12-26",
            "slot": "evening",
        },
    )
    conversation.state = State.AWAITING_CONFIRMATION.value
    db.commit()

    tms = FakeTMS()

    with pytest.raises(ValueError, match="not ready"):
        asyncio.run(
            execute_confirmed_action(db, conversation.id, tms)
        )

    assert tms.calls == []
def test_executor_does_not_repeat_action_when_already_executing(db):
    conversation = create_ready_conversation(
        db,
        Action.SCHEDULE_REATTEMPT,
        {
            "date": "2026-12-26",
            "slot": "evening",
        },
    )

    conversation.state = State.EXECUTING.value
    db.commit()

    tms = FakeTMS()

    result = asyncio.run(
        execute_confirmed_action(
            db=db,
            conversation_id=conversation.id,
            tms=tms,
        )
    )

    assert result["status"] == "already_processing"
    assert tms.calls == []


def test_executor_rejects_unsupported_action(db):
    conversation = create_ready_conversation(
        db,
        Action.NONE,
    )
    tms = FakeTMS()

    with pytest.raises(ValueError, match="Unsupported"):
        asyncio.run(
            execute_confirmed_action(db, conversation.id, tms)
        )

    assert tms.calls == []


from app.tms import TMSRejected, TMSUnavailable


@pytest.mark.parametrize(
    "action,details,method",
    [
        (
            Action.SCHEDULE_REATTEMPT,
            {"date": "2026-12-26", "slot": "evening"},
            "reattempt_verified",
        ),
        (
            Action.UPDATE_ADDRESS,
            {
                "line1": "12 Test Street",
                "landmark": "Near Test Park",
                "city": "Bengaluru",
                "pincode": "560001",
            },
            "address",
        ),
        (Action.CONFIRM_PREPAID, None, "prepaid"),
        (Action.CONFIRM_RTO, None, "rto"),
    ],
)
def test_tms_rejection_triggers_human_handoff(db, action, details, method):
    conversation = create_ready_conversation(db, action, details)

    class RejectingTMS(FakeTMS):
        async def reattempt_verified(self, *args, **kwargs):
            raise TMSRejected("Rejected")

        async def address(self, *args, **kwargs):
            raise TMSRejected("Rejected")

        async def prepaid(self, *args, **kwargs):
            raise TMSRejected("Rejected")

        async def rto(self, *args, **kwargs):
            raise TMSRejected("Rejected")

    tms = RejectingTMS()

    result = asyncio.run(
        execute_confirmed_action(db, conversation.id, tms)
    )

    db.expire_all()
    saved = db.get(Conversation, conversation.id)

    assert result["status"] == "human_handoff"
    assert saved.state == State.HANDOFF.value
    assert saved.human_takeover is True
    assert saved.outcome.endswith("REJECTED") or saved.outcome == "WRITE_REJECTED"
@pytest.mark.parametrize(
    "action,details",
    [
        (
            Action.SCHEDULE_REATTEMPT,
            {"date": "2026-12-26", "slot": "evening"},
        ),
        (
            Action.UPDATE_ADDRESS,
            {
                "line1": "12 Test Street",
                "landmark": "Near Test Park",
                "city": "Bengaluru",
                "pincode": "560001",
            },
        ),
        (Action.CONFIRM_PREPAID, None),
        (Action.CONFIRM_RTO, None),
    ],
)
def test_unverified_tms_write_triggers_human_handoff(db, action, details):
    conversation = create_ready_conversation(db, action, details)

    class UnverifiedTMS(FakeTMS):
        async def reattempt_verified(self, *args, **kwargs):
            raise TMSUnavailable("Could not verify reattempt")

        async def shipment(self, awb):
            self.calls.append(("shipment", awb))
            return {
                "awb": awb,
                "status": "NDR",
                "payment_mode": "COD",
                "address": {
                    "line1": "Wrong Address",
                    "landmark": "Wrong Landmark",
                    "city": "Wrong City",
                    "pincode": "000000",
                },
            }

    tms = UnverifiedTMS()

    result = asyncio.run(
        execute_confirmed_action(db, conversation.id, tms)
    )

    db.expire_all()
    saved = db.get(Conversation, conversation.id)

    assert result["status"] == "human_handoff"
    assert saved.state == State.HANDOFF.value
    assert saved.human_takeover is True
@pytest.mark.parametrize(
    "action,details",
    [
        (
            Action.UPDATE_ADDRESS,
            {
                "line1": "12 Test Street",
                "landmark": "Near Test Park",
                "city": "Bengaluru",
                "pincode": "560001",
            },
        ),
        (Action.CONFIRM_PREPAID, None),
        (Action.CONFIRM_RTO, None),
    ],
)
def test_failed_verification_lookup_triggers_handoff(db, action, details):
    conversation = create_ready_conversation(db, action, details)

    class FailedVerificationTMS(FakeTMS):
        async def shipment(self, awb):
            self.calls.append(("shipment", awb))
            raise TMSUnavailable("Verification lookup failed")

    tms = FailedVerificationTMS()

    result = asyncio.run(
        execute_confirmed_action(db, conversation.id, tms)
    )

    db.expire_all()
    saved = db.get(Conversation, conversation.id)

    assert result["status"] == "human_handoff"
    assert saved.state == State.HANDOFF.value
    assert saved.human_takeover is True
    assert saved.outcome.endswith("UNVERIFIED")
@pytest.mark.parametrize(
    "action,details",
    [
        (
            Action.UPDATE_ADDRESS,
            {
                "line1": "12 Test Street",
                "landmark": "Near Test Park",
                "city": "Bengaluru",
                "pincode": "560001",
            },
        ),
        (Action.CONFIRM_PREPAID, None),
        (Action.CONFIRM_RTO, None),
    ],
)
def test_tms_verification_mismatch_triggers_handoff(db, action, details):
    conversation = create_ready_conversation(db, action, details)

    class MismatchedTMS(FakeTMS):
        async def shipment(self, awb):
            self.calls.append(("shipment", awb))

            return {
                "awb": awb,
                "status": "NDR",
                "payment_mode": "COD",
                "address": {
                    "line1": "Wrong Address",
                    "landmark": "Wrong Landmark",
                    "city": "Wrong City",
                    "pincode": "000000",
                },
            }

    tms = MismatchedTMS()

    result = asyncio.run(
        execute_confirmed_action(db, conversation.id, tms)
    )

    db.expire_all()
    saved = db.get(Conversation, conversation.id)

    assert result["status"] == "human_handoff"
    assert saved.state == State.HANDOFF.value
    assert saved.human_takeover is True
    assert saved.outcome.endswith("UNVERIFIED")
def test_concurrent_executor_calls_only_execute_once(tmp_path):
    db_path = tmp_path / "concurrency.db"
    engine = create_engine(
        f"sqlite:///{db_path.as_posix()}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)

    with Session() as setup_db:
        conversation = create_ready_conversation(
            setup_db,
            Action.SCHEDULE_REATTEMPT,
            {
                "date": "2026-12-28",
                "slot": "morning",
            },
        )
        conversation_id = conversation.id

    async def run_test():
        import asyncio

        entered_tms = asyncio.Event()
        release_tms = asyncio.Event()

        class BlockingTMS(FakeTMS):
            async def reattempt_verified(
                self, awb, day, slot, conversation_id, note=""
            ):
                self.calls.append(("reattempt", awb, day, slot))
                entered_tms.set()
                await release_tms.wait()
                return {
                    "status": "REATTEMPT_SCHEDULED",
                    "next_attempt": {
                        "date": day.isoformat(),
                        "slot": slot,
                    },
                }

        tms = BlockingTMS()

        async def first_execution():
            with Session() as session:
                return await execute_confirmed_action(
                    session, conversation_id, tms
                )

        first_task = asyncio.create_task(first_execution())

        await asyncio.wait_for(entered_tms.wait(), timeout=5)
        with Session() as check_session:
            executing = check_session.get(Conversation, conversation_id)
            assert executing.state == State.EXECUTING.value
            assert executing.execution_started_at is not None

        with Session() as second_session:
            second_result = await execute_confirmed_action(
                second_session, conversation_id, tms
            )

        assert second_result["status"] == "already_processing"
        assert len(tms.calls) == 1

        release_tms.set()
        first_result = await first_task

        assert first_result["status"] == "success"
        assert len(tms.calls) == 1

    try:
        asyncio.run(run_test())
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()