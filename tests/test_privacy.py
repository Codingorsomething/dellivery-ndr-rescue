import pytest

from app.privacy import redact_pii, build_ai_context
from app.llm_classifier import redact_for_llm, may_contain_address


def test_masks_indian_phone_number():
    result = redact_pii("Call me at 9876543210")
    assert "9876543210" not in result
    assert "[PHONE REDACTED]" in result


def test_masks_email_address():
    result = redact_pii("Email test@example.com")
    assert "test@example.com" not in result
    assert "[EMAIL REDACTED]" in result


def test_masks_phone_and_email_together():
    result = redact_pii("9876543210 test@example.com")
    assert "9876543210" not in result
    assert "test@example.com" not in result


def test_rejects_non_string_message():
    with pytest.raises(TypeError):
        redact_pii(9876543210)


def test_ai_context_only_contains_allowlisted_fields():
    result = build_ai_context({
        "intent": "SLOT_REQUEST",
        "language": "en",
        "failure_reason": "customer_unavailable",
        "payment_mode": "COD",
        "brand": "Wakefit",
        "phone": "9876543210",
        "address": "108 Civil Lines",
        "message": "Deliver tomorrow",
        "awb": "DLV123",
    })

    assert result == {
        "intent": "SLOT_REQUEST",
        "language": "en",
        "failure_reason": "customer_unavailable",
        "payment_mode": "COD",
        "brand": "Wakefit",
    }


def test_rejects_non_dictionary_ai_context():
    with pytest.raises(TypeError):
        build_ai_context("customer data")


def test_empty_context_is_safe():
    assert build_ai_context({}) == {}
def test_llm_redacts_phone_number():
    result = redact_for_llm("Call me at 9876543210")
    assert "9876543210" not in result
    assert "[PHONE REDACTED]" in result


def test_llm_redacts_email():
    result = redact_for_llm("Email me at test@example.com")
    assert "test@example.com" not in result
    assert "[EMAIL REDACTED]" in result


@pytest.mark.parametrize("message", [
    "12 MG Road, Bengaluru 560001",
    "My address is 24 Park Street",
    "Please deliver to my apartment",
    "My name is Rahul",
    "I am called Priya",
    "This is Arjun",
])
def test_detects_sensitive_address_or_name_message(message):
    assert may_contain_address(message) is True


@pytest.mark.parametrize("message", [
    "Please reschedule delivery tomorrow",
    "Can you send it in the evening?",
])
def test_allows_normal_delivery_messages(message):
    assert may_contain_address(message) is False