
import json
import logging
import os
import re

import httpx

from app.costs import record_llm_call

from app.conversation import Intent
from app.message_understanding import detect_intent, detect_language
from app.privacy import redact_pii

logger = logging.getLogger(__name__)

ALLOWED_LLM_INTENTS = {
    Intent.SLOT_REQUEST,
    Intent.ADDRESS_UPDATE,
    Intent.PREPAID,
    Intent.REFUSAL,
    Intent.NEVER_ORDERED,
    Intent.OFF_TOPIC,
}

SYSTEM_PROMPT = """
You classify customer messages for a failed-delivery support service.

Return ONLY a JSON object:
{"intent":"INTENT_LABEL"}

Allowed labels:
SLOT_REQUEST, ADDRESS_UPDATE, PREPAID,
REFUSAL, NEVER_ORDERED, OFF_TOPIC, UNKNOWN.

Rules:
- Classify only the customer's apparent intent.
- Do not execute actions or suggest that an action was completed.
- A request to reschedule delivery is SLOT_REQUEST.
- A request to correct delivery details is ADDRESS_UPDATE.
- A request to pay online is PREPAID.
- A clear refusal or cancellation is REFUSAL.
- A customer who says they never placed the order is NEVER_ORDERED.
- Messages unrelated to delivery support are OFF_TOPIC.
- Ambiguous messages are UNKNOWN.
- Never classify a simple yes/no as confirmation or denial.
- Never classify STOP or abusive messages. Those are handled separately.
"""


def redact_for_llm(message: str) -> str:
    """Conservatively remove common personal identifiers before external AI calls."""
    text = redact_pii(message)

    text = re.sub(
        r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b",
        "[EMAIL]",
        text,
        flags=re.IGNORECASE,
    )

    text = re.sub(
        r"(?<!\d)(?:\+?91[\s-]?)?[6-9]\d{9}(?!\d)",
        "[PHONE]",
        text,
    )

    text = re.sub(r"\b\d{6}\b", "[PINCODE]", text)

    text = re.sub(
        r"\b(?:AWB|TRACKING|ORDER)[\s:#-]*[A-Z0-9-]{6,}\b",
        "[REFERENCE]",
        text,
        flags=re.IGNORECASE,
    )

    return text[:1000]


def parse_intent(response_text: str) -> Intent:
    """Accept only an exact, explicitly allowed intent label."""
    try:
        payload = json.loads(response_text)
        label = payload.get("intent") if isinstance(payload, dict) else None
        intent = Intent(label)
    except (ValueError, TypeError, json.JSONDecodeError):
        return Intent.UNKNOWN

    return intent if intent in ALLOWED_LLM_INTENTS else Intent.UNKNOWN


async def classify_with_gemini(message: str) -> Intent:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return Intent.UNKNOWN

    model = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model}:generateContent"
    )

    payload = {
        "systemInstruction": {
            "parts": [{"text": SYSTEM_PROMPT}]
        },
        "contents": [{
            "role": "user",
            "parts": [{"text": redact_for_llm(message)}],
        }],
        "generationConfig": {
            "responseMimeType": "application/json",
            "maxOutputTokens": 100,
        },
    }

    record_llm_call("gemini")
    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.post(
            url,
            headers={"x-goog-api-key": api_key},
            json=payload,
        )
        response.raise_for_status()
        data = response.json()

    text = data["candidates"][0]["content"]["parts"][0]["text"]
    return parse_intent(text)


async def classify_with_groq(message: str) -> Intent:
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        return Intent.UNKNOWN

    model = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")

    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": redact_for_llm(message)},
        ],
        "max_completion_tokens": 100,
        "response_format": {"type": "json_object"},
    }

    record_llm_call("groq")
    async with httpx.AsyncClient(timeout=8.0) as client:
        response = await client.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {api_key}"},
            json=payload,
        )
        response.raise_for_status()
        data = response.json()

    text = data["choices"][0]["message"]["content"]
    return parse_intent(text)
def may_contain_address(message: str) -> bool:
    """Conservatively identify messages that may contain address details."""
    text = message.lower()
    name_patterns = [
        r"\bmy name is\b",
        r"\bi am called\b",
        r"\bthis is [a-z]+\b",
        r"\bi'm [a-z]+\b",
    ]

    if any(re.search(pattern, text) for pattern in name_patterns):
        return True

    address_terms = [
        "house no", "house number", "flat no", "flat number",
        "apartment", "building", "street", "road", "layout",
        "landmark", "pincode", "pin code", "my address",
        "address is", "deliver to", "near ",
        "முகவரி", "தெரு", "சாலை",
        "पता", "मकान", "सड़क", "गली",
    ]

    if any(term in text for term in address_terms):
        return True

    # Address-like numeric details, including house numbers.
    if re.search(r"\b\d{1,5}\b", text):
        return True

    return False


async def detect_intent_with_fallback(message: str) -> Intent:
    """
    Rules first. Gemini second. Groq third.
    Messages potentially containing address details never reach external LLMs.
    """

    if not isinstance(message, str) or not message.strip():
        return Intent.UNKNOWN

    rule_intent = detect_intent(message)

    if rule_intent != Intent.UNKNOWN:
        return rule_intent

    if may_contain_address(message):
        logger.info("External LLM skipped for potentially sensitive message")
        return Intent.UNKNOWN

    if not os.getenv("GEMINI_API_KEY") and not os.getenv("GROQ_API_KEY"):
        return Intent.UNKNOWN

    try:
        result = await classify_with_gemini(message)
        if result != Intent.UNKNOWN:
            return result
    except Exception as exc:
        logger.warning("Gemini classification failed: %s", type(exc).__name__)

    try:
        result = await classify_with_groq(message)
        if result != Intent.UNKNOWN:
            return result
    except Exception as exc:
        logger.warning("Groq classification failed: %s", type(exc).__name__)

    return Intent.UNKNOWN

def detect_customer_language(message: str) -> str:
    return detect_language(message)
