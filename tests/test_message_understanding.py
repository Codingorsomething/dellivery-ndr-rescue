import pytest

from app.conversation import Intent
from app.message_understanding import detect_intent


@pytest.mark.parametrize("message, expected", [
    ("STOP", Intent.STOP),
    ("Please stop messaging me", Intent.STOP),
    ("Reschedule delivery tomorrow", Intent.SLOT_REQUEST),
    ("Haan kal bhejo", Intent.SLOT_REQUEST),
    ("पता बदलना है", Intent.ADDRESS_UPDATE),
    ("முகவரி மாற்று", Intent.ADDRESS_UPDATE),
    ("Pay online please", Intent.PREPAID),
    ("I never ordered this", Intent.NEVER_ORDERED),
    ("मैंने ऑर्डर नहीं किया", Intent.NEVER_ORDERED),
    ("I don't want this order", Intent.REFUSAL),
    ("ஆம்", Intent.CONFIRM),
    ("No, don't do it", Intent.DENY),
    ("", Intent.UNKNOWN),
    ("What's the cricket score?", Intent.OFF_TOPIC),
])
def test_detect_intent(message, expected):
    assert detect_intent(message) == expected
