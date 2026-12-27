from app.replies import T, localize


def test_every_reply_is_translated():
    for english in T:
        for language in ("hinglish", "hi", "ta"):
            assert localize(english, language) != english
    assert localize(next(iter(T)), "en") == next(iter(T))


def test_scheduled_message_and_read_back():
    text = "Your delivery has been scheduled for 2026-12-28 during the evening slot."
    assert "மாலை" in localize(text, "ta")
    ask = ("Please confirm: should we reattempt delivery on 28 December 2026 "
           "during the evening slot? Reply YES to confirm or NO to cancel.")
    assert "28 December 2026" in localize(ask, "hi") and "शाम" in localize(ask, "hi")
