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