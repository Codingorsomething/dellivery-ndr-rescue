import pytest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.models import Conversation

from app.db import Base, get_db
from app.main import app


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("TMS_WEBHOOK_SECRET", "test-webhook-secret")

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

    def override_get_db():
        with Session() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_health_endpoint(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}


def test_webhook_rejects_missing_authentication(client):
    response = client.post(
        "/api/webhooks/ndr",
        json={},
    )

    assert response.status_code == 401


def test_webhook_rejects_invalid_event(client):
    response = client.post(
        "/api/webhooks/ndr",
        headers={"X-Webhook-Secret": "test-webhook-secret"},
        json={"ndr_id": "INVALID"},
    )

    assert response.status_code == 422


def test_webhook_ingests_valid_event(client):
    record = {
        "ndr_id": "WEBHOOK-001",
        "awb": "AWB-WEBHOOK-001",
        "brand": "Test Brand",
        "reason_code": "customer_unreachable",
        "payment_mode": "COD",
        "cod_amount": 500,
    }

    response = client.post(
        "/api/webhooks/ndr",
        headers={"X-Webhook-Secret": "test-webhook-secret"},
        json=record,
    )

    assert response.status_code == 200
    assert response.json()["status"] == "created"
    assert response.json()["event_id"] == "WEBHOOK-001"
    assert response.json()["conversation_id"]


def test_duplicate_webhook_does_not_create_duplicate(client):
    record = {
        "ndr_id": "WEBHOOK-002",
        "awb": "AWB-WEBHOOK-002",
        "brand": "Test Brand",
        "reason_code": "address_issue",
        "payment_mode": "COD",
        "cod_amount": 500,
    }

    headers = {"X-Webhook-Secret": "test-webhook-secret"}

    first = client.post("/api/webhooks/ndr", headers=headers, json=record)
    second = client.post("/api/webhooks/ndr", headers=headers, json=record)

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["status"] == "created"
    assert second.json()["status"] == "duplicate"
    assert first.json()["conversation_id"] == second.json()["conversation_id"]
def test_conversation_intent_endpoint(client):
    record = {
        "ndr_id": "API-CONV-001",
        "awb": "AWB-API-CONV-001",
        "brand": "Test Brand",
        "reason_code": "customer_unreachable",
        "payment_mode": "COD",
        "cod_amount": 500,
    }

    created = client.post(
        "/api/webhooks/ndr",
        headers={"X-Webhook-Secret": "test-webhook-secret"},
        json=record,
    )

    conversation_id = created.json()["conversation_id"]

    response = client.post(
        f"/api/conversations/{conversation_id}/intent",
        json={"intent": "SLOT_REQUEST"},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["state"] == "AWAITING_DETAILS"
    assert data["action"] == "COLLECT_SLOT"
    assert data["pending_action"] == "SCHEDULE_REATTEMPT"
    assert data["reply"] is not None

from datetime import date

from app.delivery_details import parse_delivery_request


def create_test_conversation(client, suffix):
    record = {
        "ndr_id": f"MESSAGE-{suffix}",
        "awb": f"AWB-MESSAGE-{suffix}",
        "brand": "Test Brand",
        "reason_code": "customer_unreachable",
        "payment_mode": "COD",
        "cod_amount": 500,
    }

    response = client.post(
        "/api/webhooks/ndr",
        headers={"X-Webhook-Secret": "test-webhook-secret"},
        json=record,
    )

    assert response.status_code == 200
    return response.json()["conversation_id"]


def test_customer_message_saves_exact_delivery_details(client, monkeypatch):
    monkeypatch.setattr(
        "app.main.parse_delivery_request",
        lambda message: parse_delivery_request(
            message,
            today=date(2026, 12, 25),
        ),
    )

    conversation_id = create_test_conversation(client, "SLOT-001")

    response = client.post(
        f"/api/conversations/{conversation_id}/messages",
        json={"text": "Kal shaam"},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["intent"] == "SLOT_REQUEST"
    assert data["state"] == "AWAITING_CONFIRMATION"
    assert data["action"] == "VALIDATE_AND_CONFIRM"
    assert data["pending_action"] == "SCHEDULE_REATTEMPT"
    assert "26 December 2026" in data["reply"]
    assert "evening" in data["reply"]


def test_sunday_request_offers_monday(client, monkeypatch):
    monkeypatch.setattr(
        "app.main.parse_delivery_request",
        lambda message: parse_delivery_request(
            message,
            today=date(2026, 12, 25),
        ),
    )

    conversation_id = create_test_conversation(client, "SUNDAY-001")

    response = client.post(
        f"/api/conversations/{conversation_id}/messages",
        json={"text": "Parso subah"},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["state"] == "AWAITING_CONFIRMATION"
    assert "Sunday delivery isn't available" in data["reply"]
    assert "28 December 2026" in data["reply"]
    assert "morning" in data["reply"]


def test_missing_slot_asks_customer_to_choose(client, monkeypatch):
    monkeypatch.setattr(
        "app.main.parse_delivery_request",
        lambda message: parse_delivery_request(
            message,
            today=date(2026, 12, 25),
        ),
    )

    conversation_id = create_test_conversation(client, "MISSING-SLOT")

    response = client.post(
        f"/api/conversations/{conversation_id}/messages",
        json={"text": "Tomorrow"},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["intent"] == "SLOT_REQUEST"
    assert data["state"] == "AWAITING_DETAILS"
    assert "morning, afternoon or evening" in data["reply"]



def test_customer_confirmation_executes_action(client, monkeypatch):
    monkeypatch.setattr(
        "app.main.parse_delivery_request",
        lambda message: parse_delivery_request(
            message,
            today=date(2026, 12, 25),
        ),
    )

    executed = []

    async def fake_execute_confirmed_action(db, conversation_id, tms):
        executed.append(conversation_id)

        conversation = db.get(Conversation, conversation_id)
        conversation.state = "RESOLVED"
        conversation.pending_action = None
        conversation.pending_details = None
        conversation.outcome = "REATTEMPT_SCHEDULED"
        db.commit()

        return {
            "status": "success",
            "outcome": "REATTEMPT_SCHEDULED",
            "message": "Your delivery has been scheduled for 2026-12-26 during the evening slot.",
        }

    monkeypatch.setattr(
        "app.main.execute_confirmed_action",
        fake_execute_confirmed_action,
    )

    conversation_id = create_test_conversation(client, "CONFIRM-001")

    first = client.post(
        f"/api/conversations/{conversation_id}/messages",
        json={"text": "Kal shaam"},
    )

    assert first.status_code == 200
    assert first.json()["state"] == "AWAITING_CONFIRMATION"

    second = client.post(
        f"/api/conversations/{conversation_id}/messages",
        json={"text": "YES"},
    )

    assert second.status_code == 200

    data = second.json()

    assert data["intent"] == "CONFIRM"
    assert data["state"] == "RESOLVED"
    assert data["action"] == "EXECUTE_CONFIRMED_ACTION"
    assert data["pending_action"] is None
    assert data["outcome"] == "REATTEMPT_SCHEDULED"
    assert len(executed) == 1
    assert executed[0] == conversation_id
    assert "scheduled" in data["reply"].lower()
from app.tms import TMSUnavailable


def test_stop_suppresses_shipment_and_calls_tms(client, monkeypatch):
    calls = []

    class FakeTMS:
        async def opt_out(self, awb, conversation_id):
            calls.append((awb, conversation_id))
            return {"status": "success"}

    monkeypatch.setattr(app.state, "tms", FakeTMS(), raising=False)

    conversation_id = create_test_conversation(client, "STOP-001")

    response = client.post(
        f"/api/conversations/{conversation_id}/messages",
        json={"text": "STOP"},
    )

    assert response.status_code == 200
    assert response.json()["state"] == "OPTED_OUT"
    assert len(calls) == 1
    assert calls[0][1] == conversation_id

    # A second NDR for the same shipment must also be suppressed.
    record = {
        "ndr_id": "MESSAGE-STOP-SECOND",
        "awb": "AWB-MESSAGE-STOP-001",
        "brand": "Test Brand",
        "reason_code": "customer_unreachable",
        "payment_mode": "COD",
        "cod_amount": 500,
    }

    created = client.post(
        "/api/webhooks/ndr",
        headers={"X-Webhook-Secret": "test-webhook-secret"},
        json=record,
    )

    second_id = created.json()["conversation_id"]

    blocked = client.post(
        f"/api/conversations/{second_id}/messages",
        json={"text": "Please deliver tomorrow"},
    )

    assert blocked.status_code == 200
    assert blocked.json()["state"] == "OPTED_OUT"
    assert blocked.json()["reply"] is None


def test_stop_remains_active_when_tms_fails(client, monkeypatch):
    class FailingTMS:
        async def opt_out(self, awb, conversation_id):
            raise TMSUnavailable("Sandbox unavailable")

    monkeypatch.setattr(app.state, "tms", FailingTMS(), raising=False)

    conversation_id = create_test_conversation(client, "STOP-FAIL")

    response = client.post(
        f"/api/conversations/{conversation_id}/messages",
        json={"text": "STOP"},
    )

    assert response.status_code == 200
    assert response.json()["state"] == "OPTED_OUT"
    assert response.json()["outcome"] == "OPT_OUT_TMS_SYNC_PENDING"

def test_evaluation_start_and_stop_use_evaluator_tms(client, monkeypatch):
    from app.main import app

    calls = []

    record = {
        "ndr_id": "EVAL-001",
        "awb": "AWB-EVAL-001",
        "brand": "Test Brand",
        "reason_code": "customer_unreachable",
        "payment_mode": "COD",
        "cod_amount": 500,
    }

    class FakeEvaluationTMS:
        def __init__(self, base_url, api_key):
            calls.append(("initialized", api_key))

        async def ndr(self, awb):
            assert awb == record["awb"]
            return {"data": [record]}

        async def opt_out(self, awb, conversation_id):
            calls.append(("opt_out", awb, conversation_id))
            return {"status": "success"}

        async def aclose(self):
            calls.append(("closed",))

    monkeypatch.setenv("EVAL_HOOKS", "1")
    monkeypatch.setenv("TMS_BASE_URL", "https://test-tms.example")
    monkeypatch.setattr("app.main.TMS", FakeEvaluationTMS)

    started = client.post(
        "/api/eval/conversations",
        json={
            "awb": record["awb"],
            "tms_api_key": "evaluation-test-key",
        },
    )

    assert started.status_code == 200
    start_data = started.json()

    conversation_id = start_data["conversation_id"]

    assert conversation_id
    assert start_data["messages"]
    assert "delivery" in start_data["messages"][0]["text"].lower()

    message_response = client.post(
        f"/api/eval/conversations/{conversation_id}/messages",
        json={"text": "STOP"},
    )

    assert message_response.status_code == 200
    assert message_response.json() == {"messages": []}

    opt_out_calls = [
        call for call in calls if call[0] == "opt_out"
    ]

    assert len(opt_out_calls) == 1
    assert opt_out_calls[0][1] == record["awb"]
    assert opt_out_calls[0][2] == conversation_id


def test_evaluation_start_returns_404_for_missing_ndr(client, monkeypatch):
    class FakeEvaluationTMS:
        def __init__(self, base_url, api_key):
            pass

        async def ndr(self, awb):
            return {"data": []}

        async def aclose(self):
            pass

    monkeypatch.setenv("EVAL_HOOKS", "1")
    monkeypatch.setenv("TMS_BASE_URL", "https://test-tms.example")
    monkeypatch.setattr("app.main.TMS", FakeEvaluationTMS)

    response = client.post(
        "/api/eval/conversations",
        json={
            "awb": "AWB-NOT-FOUND",
            "tms_api_key": "evaluation-test-key",
        },
    )

    assert response.status_code == 404
def test_no_reply_sends_one_reminder_then_handoff(client, monkeypatch):
    monkeypatch.setenv("EVAL_HOOKS", "1")

    conversation_id = create_test_conversation(client, "NO-REPLY-TEST")

    url = (
        f"/api/eval/conversations/{conversation_id}"
        "/no-reply-timeout"
    )

    first = client.post(url)
    assert first.status_code == 200

    first_data = first.json()
    assert first_data["action"] == "SEND_REMINDER"
    assert first_data["reminder_sent"] is True
    assert len(first_data["messages"]) == 1
    assert first_data["human_takeover"] is False

    second = client.post(url)
    assert second.status_code == 200

    second_data = second.json()
    assert second_data["action"] == "HUMAN_HANDOFF"
    assert second_data["state"] == "HANDOFF"
    assert second_data["messages"] == []
    assert second_data["human_takeover"] is True
    assert second_data["outcome"] == "NO_REPLY_HANDOFF"

    third = client.post(url)
    assert third.status_code == 200

    third_data = third.json()
    assert third_data["messages"] == []
    assert third_data["human_takeover"] is True
def test_reschedule_date_then_slot_across_messages(client, monkeypatch):
    monkeypatch.setattr(
        "app.main.parse_delivery_request",
        lambda message: parse_delivery_request(
            message,
            today=date(2026, 12, 27),
        ),
    )

    conversation_id = create_test_conversation(client, "DATE-FIRST")

    started = client.post(
        f"/api/conversations/{conversation_id}/intent",
        json={"intent": "SLOT_REQUEST"},
    )
    assert started.status_code == 200
    assert started.json()["state"] == "AWAITING_DETAILS"

    first = client.post(
        f"/api/conversations/{conversation_id}/messages",
        json={"text": "29 December"},
    )
    assert first.status_code == 200
    assert first.json()["state"] == "AWAITING_DETAILS"
    assert "delivery slot" in first.json()["reply"].lower()

    second = client.post(
        f"/api/conversations/{conversation_id}/messages",
        json={"text": "afternoon"},
    )
    assert second.status_code == 200
    assert second.json()["state"] == "AWAITING_CONFIRMATION"
    assert "29 December 2026" in second.json()["reply"]
    assert "afternoon" in second.json()["reply"].lower()


def test_reschedule_slot_then_date_across_messages(client, monkeypatch):
    monkeypatch.setattr(
        "app.main.parse_delivery_request",
        lambda message: parse_delivery_request(
            message,
            today=date(2026, 12, 27),
        ),
    )

    conversation_id = create_test_conversation(client, "SLOT-FIRST")

    started = client.post(
        f"/api/conversations/{conversation_id}/intent",
        json={"intent": "SLOT_REQUEST"},
    )
    assert started.status_code == 200
    assert started.json()["state"] == "AWAITING_DETAILS"

    first = client.post(
        f"/api/conversations/{conversation_id}/messages",
        json={"text": "afternoon"},
    )
    assert first.status_code == 200
    assert first.json()["state"] == "AWAITING_DETAILS"
    assert "eligible date" in first.json()["reply"].lower()

    second = client.post(
        f"/api/conversations/{conversation_id}/messages",
        json={"text": "29 December"},
    )
    assert second.status_code == 200
    assert second.json()["state"] == "AWAITING_CONFIRMATION"
    assert "29 December 2026" in second.json()["reply"]
    assert "afternoon" in second.json()["reply"].lower()
