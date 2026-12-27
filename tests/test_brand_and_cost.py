import json

from app.brand_config import is_allowed
from app.conversation import Intent
from app.costs import cost_report
from app.greetings import greeting_for


def test_brand_limits_actions_but_never_stop(tmp_path, monkeypatch):
    path = tmp_path / "b.json"
    path.write_text(json.dumps({"default": {"allowed_actions": ["reattempt"]}, "brands": {}}))
    monkeypatch.setenv("BRAND_CONFIG", str(path))
    assert is_allowed("X", Intent.SLOT_REQUEST)
    assert not is_allowed("X", Intent.PREPAID)
    assert is_allowed("X", Intent.STOP)


def test_greeting_respects_brand_language_and_tone():
    text = greeting_for("COD_NOT_READY", "ta", {"languages": ["en"], "tone": "formal"})
    assert text.startswith("Dear customer")


def test_cost_per_rescue():
    assert cost_report(0, 10, 1, 2)["cost_per_rescued_inr"] == 5.75
    assert cost_report(0, 0, 0, 0)["cost_per_rescued_inr"] is None
