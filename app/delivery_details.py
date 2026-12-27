import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo


IST = ZoneInfo("Asia/Kolkata")


@dataclass(frozen=True)
class DeliveryRequest:
    valid: bool
    delivery_date: date | None
    slot: str | None
    reason: str | None = None
    suggested_date: date | None = None


SLOT_PATTERNS = {
    "morning": [
        r"\bmorning\b", r"\bsubah\b", r"सुबह",
        r"காலை",
    ],
    "afternoon": [
        r"\bafternoon\b", r"\bnoon\b", r"\bdupehar\b", r"\bdopahar\b", r"\bdupahar\b", r"மதியம்",
        r"दोपहर", r"பிற்பகல்",
    ],
    "evening": [
        r"\bevening\b", r"\bshaam\b", r"\bsham\b",
        r"शाम", r"மாலை",
    ],
}


def get_today() -> date:
    return datetime.now(IST).date()


def next_eligible_date(day: date) -> date:
    while day.weekday() == 6:
        day += timedelta(days=1)
    return day


def parse_delivery_request(
    message: str,
    today: date | None = None,
) -> DeliveryRequest:

    if not isinstance(message, str) or not message.strip():
        return DeliveryRequest(False, None, None, "empty_message")

    today = today or get_today()
    text = message.lower().strip()

    # Parse relative dates.
    if re.search(r"\b(parso|day after tomorrow)\b|परसों|நாளை மறுநாள்", text):
        requested = today + timedelta(days=2)

    elif re.search(r"\b(kal|tomorrow)\b|कल|நாளை", text):
        requested = today + timedelta(days=1)

    elif re.search(r"\b(today|aaj)\b|आज|இன்று", text):
        requested = today

    else:
        requested = None

    # Parse explicit DD-MM-YYYY or DD/MM/YYYY.
        # Parse explicit DD-MM-YYYY, DD/MM/YYYY or YYYY-MM-DD.
    if requested is None:
        iso_match = re.search(
            r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b",
            text,
        )

        dmy_match = re.search(
            r"\b(\d{1,2})[-/](\d{1,2})[-/](\d{4})\b",
            text,
        )

        try:
            if iso_match:
                requested = date(
                    int(iso_match.group(1)),
                    int(iso_match.group(2)),
                    int(iso_match.group(3)),
                )
            elif dmy_match:
                requested = date(
                    int(dmy_match.group(3)),
                    int(dmy_match.group(2)),
                    int(dmy_match.group(1)),
                )
        except ValueError:
            return DeliveryRequest(
                False, None, None, "invalid_date"
            )

    # Parse weekdays within the permitted window.
    if requested is None:
        weekdays = {
            "monday": 0, "mon": 0,
            "tuesday": 1, "tue": 1,
            "wednesday": 2, "wed": 2,
            "thursday": 3, "thu": 3,
            "friday": 4, "fri": 4,
            "saturday": 5, "sat": 5,
            "sunday": 6, "sun": 6,
        }

        for name, weekday in weekdays.items():
            if re.search(rf"\b{re.escape(name)}\b", text):
                offset = (weekday - today.weekday()) % 7
                requested = today + timedelta(days=offset)
                break

    if requested is None:
        return DeliveryRequest(
            False, None, None, "date_not_recognised"
        )

    # Extract delivery slot.
    slot = None

    for slot_name, patterns in SLOT_PATTERNS.items():
        if any(re.search(pattern, text) for pattern in patterns):
            slot = slot_name
            break

    if slot is None:
        return DeliveryRequest(
            False, requested, None, "slot_not_recognised"
        )

    # Enforce today through three days ahead.
    if requested < today or requested > today + timedelta(days=3):
        return DeliveryRequest(
            False, requested, slot, "date_out_of_range"
        )

    # Sunday is never eligible.
    if requested.weekday() == 6:
        return DeliveryRequest(
            False,
            requested,
            slot,
            "sunday_not_available",
            next_eligible_date(requested + timedelta(days=1)),
        )

    return DeliveryRequest(
        True,
        requested,
        slot,
    )