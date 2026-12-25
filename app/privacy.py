import re
from typing import Any


PHONE_PATTERN = re.compile(
    r"(?<!\w)(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?!\w)"
)

EMAIL_PATTERN = re.compile(
    r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b",
    re.IGNORECASE,
)

AI_CONTEXT_ALLOWLIST = frozenset({
    "intent",
    "language",
    "failure_reason",
    "payment_mode",
    "brand",
})


def redact_pii(text: str) -> str:
    """Mask common phone numbers and email addresses."""
    if not isinstance(text, str):
        raise TypeError("text must be a string")

    text = EMAIL_PATTERN.sub("[EMAIL REDACTED]", text)
    text = PHONE_PATTERN.sub("[PHONE REDACTED]", text)

    return text


def build_ai_context(data: dict[str, Any]) -> dict[str, Any]:
    """Allow only explicitly approved structured fields into AI context."""

    if not isinstance(data, dict):
        raise TypeError("data must be a dictionary")

    return {
        key: value
        for key, value in data.items()
        if key in AI_CONTEXT_ALLOWLIST
        and isinstance(value, (str, int, float, bool))
    }