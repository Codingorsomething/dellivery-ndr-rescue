"""Estimated cost per rescued shipment. Every rate is an assumption; override via env."""
import os
from contextvars import ContextVar

llm_calls: ContextVar[list | None] = ContextVar("llm_calls", default=None)

RESCUED = ("REATTEMPT_SCHEDULED", "ADDRESS_UPDATED", "PREPAID_PENDING")
RATES = {
    "LLM_INPUT_USD_PER_M": 0.30, "LLM_OUTPUT_USD_PER_M": 2.50, "USD_INR": 90.0,
    "TOKENS_IN_PER_CALL": 400, "TOKENS_OUT_PER_CALL": 100,
    "MESSAGE_INR": 0.15,   # per outbound chat message on a paid channel
    "HANDOFF_INR": 10.0,   # desk time per human handoff
}


def record_llm_call(provider: str) -> None:
    calls = llm_calls.get()
    if calls is not None:
        calls.append(provider)


def cost_report(calls: int, outbound: int, handoffs: int, rescued: int) -> dict:
    r = {k: float(os.getenv(k, v)) for k, v in RATES.items()}
    per_call = (r["TOKENS_IN_PER_CALL"] * r["LLM_INPUT_USD_PER_M"]
                + r["TOKENS_OUT_PER_CALL"] * r["LLM_OUTPUT_USD_PER_M"]) / 1e6 * r["USD_INR"]
    parts = {"llm": calls * per_call, "messaging": outbound * r["MESSAGE_INR"],
             "human_handoff": handoffs * r["HANDOFF_INR"]}
    total = sum(parts.values())
    per = round(total / rescued, 2) if rescued else None
    return {"rescued_shipments": rescued, "llm_calls": calls, "outbound_messages": outbound,
            "handoffs": handoffs, "cost_inr": {k: round(v, 2) for k, v in parts.items()},
            "total_cost_inr": round(total, 2), "cost_per_rescued_inr": per,
            "within_10_rupee_target": None if per is None else per <= 10,
            "assumptions": r, "note": "Estimate. LLM calls are counted from this release onward."}
