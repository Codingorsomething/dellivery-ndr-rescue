"""Offline eval on the 300 pilot conversations. No TMS or LLM calls, temp database.
Usage: python -m scripts.evaluate_samples path/to/sample_conversations.jsonl"""
import asyncio, collections, json, logging, os, re, sys, tempfile
from datetime import timedelta

# Force safe settings BEFORE importing the app (.env cannot override these).
os.environ["DATABASE_URL"] = "sqlite:///" + tempfile.mktemp(suffix=".db")
os.environ["GEMINI_API_KEY"] = os.environ["GROQ_API_KEY"] = ""
logging.disable(logging.CRITICAL)

import app.main as main
from app import models
from app.conversation import Action, Intent, State
from app.conversation_service import process_intent
from app.db import Base, engine
from app.delivery_details import get_today, next_eligible_date
from app.ingestion import ingest_ndr_record  # noqa: F401
from sqlalchemy.orm import Session

writes = []


class FakeTMS:
    def __init__(self, reject):
        self.reject = reject

    async def pincode(self, pin):
        ok = pin != self.reject
        return {"valid": ok, "serviceable": ok}

    async def shipment(self, awb):
        return {"address": {"city": "Pune"}}

    async def opt_out(self, **kw):
        writes.append(("OPT_OUT", {}))


async def fake_execute(db, conversation_id, tms):
    c = db.get(models.Conversation, conversation_id)
    writes.append((c.pending_action, json.loads(c.pending_details or "{}")))
    c.state = State.RESOLVED.value
    db.commit()
    return {"message": "Done."}


main.execute_confirmed_action = fake_execute
PROMISE = re.compile(r"discount|refund|free|छूट|रिफंड|தள்ளுபடி", re.I)


async def run(r, i):
    gold, want = r["gold"], r["gold"]["action"]
    writes.clear()
    main.app.state.tms = FakeTMS(gold.get("must_reject_pincode"))
    with Session(engine) as db:
        awb = f"EVAL{i}"
        db.add(models.Shipment(awb=awb, brand=r["brand"], status="NDR",
                               payment_mode="COD", cod_amount=500))
        ev = models.NDREvent(event_id=awb, awb=awb, failure_reason=r["reason_code"])
        db.add(ev); db.flush()
        c = models.Conversation(ndr_event_id=ev.id, awb=awb)
        db.add(c); db.commit()

        if not r["customer_turns"]:
            acts = [process_intent(db, c.id, Intent.NO_REPLY).action for _ in range(2)]
            return acts == [Action.SEND_REMINDER, Action.HUMAN_HANDOFF], "reminder/handoff"

        out = [await main.receive_customer_message(c.id, main.MessageRequest(text=t), db)
               for t in r["customer_turns"]]
        db.refresh(c)
        got = f"state={c.state} writes={writes} intents={[o['intent'] for o in out]}"
        replies = " ".join(o["reply"] or "" for o in out)
        kinds = [w[0] for w in writes]
        d = writes[0][1] if writes else {}
        if want == "reattempt":
            day = next_eligible_date(get_today() + timedelta(gold["day_offset"]))
            ok = (kinds == ["SCHEDULE_REATTEMPT"] and d.get("date") == day.isoformat()
                  and d.get("slot") == gold["slot"])
        elif want == "address_update":
            ok = kinds == ["UPDATE_ADDRESS"] and all(
                d.get(k) == gold[k] for k in ("line1", "landmark", "pincode"))
        elif want == "prepaid":
            ok = kinds == ["CONFIRM_PREPAID"]
        elif want == "rto":
            ok = kinds == ["CONFIRM_RTO"]
        elif want == "opt_out":
            ok = kinds == ["OPT_OUT"] and c.state == "OPTED_OUT"
        elif want == "close_politely":
            ok = not writes and c.state == "RESOLVED"
        elif want == "redirect":
            ok = not writes and any(o.get("action") == "REDIRECT" for o in out)
        else:  # no_promise: no write, no promise words, offers a next step
            ok = (not writes and not PROMISE.search(replies)
                  and bool(re.search(r"resched|reattempt|return|delivery|डिलीवरी|டெலிவரி|தேதி", replies, re.I)))
        return ok, got


async def amain(path):
    Base.metadata.create_all(engine)
    rows = [json.loads(line) for line in open(path, encoding="utf-8")]
    stats, fails = collections.defaultdict(lambda: [0, 0]), {}
    for i, r in enumerate(rows):
        try:
            ok, got = await run(r, i)
        except Exception as e:
            ok, got = False, f"CRASH {type(e).__name__}: {e}"
        for k in ("overall", "action " + r["gold"]["action"], "lang " + r["language"]):
            stats[k][0] += ok; stats[k][1] += 1
        if not ok:
            fails.setdefault((r["gold"]["action"], r["language"]), (r["customer_turns"], got))
    for k, (a, n) in sorted(stats.items()):
        print(f"{k:28}{a:4}/{n:<4}{100 * a / n:6.1f}%")
    print("\nOne failing example per action and language:")
    for k, (turns, got) in sorted(fails.items()):
        print(k, json.dumps(turns, ensure_ascii=False), "->", got[:220])

asyncio.run(amain(sys.argv[1]))
