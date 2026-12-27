"""Per-brand tone, allowed actions and languages, read from config/brands.json."""
import json, os
from pathlib import Path

from app.conversation import Intent

DEFAULT_PATH = Path(__file__).resolve().parent.parent / "config" / "brands.json"
NEEDS = {
    Intent.SLOT_REQUEST: "reattempt", Intent.ADDRESS_UPDATE: "address",
    Intent.DETAILS_PROVIDED: "address", Intent.PREPAID: "prepaid",
    Intent.REFUSAL: "rto", Intent.NEVER_ORDERED: "rto",
}


def all_brand_settings() -> dict:
    return json.loads(Path(os.getenv("BRAND_CONFIG", DEFAULT_PATH)).read_text(encoding="utf-8"))


def brand_settings(brand: str | None) -> dict:
    data = all_brand_settings()
    overrides = {k.lower(): v for k, v in data.get("brands", {}).items()}
    return {**data["default"], **overrides.get((brand or "").lower(), {})}


def is_allowed(brand: str | None, intent: Intent) -> bool:
    """STOP, abuse and other safety intents are never blocked."""
    action = NEEDS.get(intent)
    return action is None or action in brand_settings(brand)["allowed_actions"]
