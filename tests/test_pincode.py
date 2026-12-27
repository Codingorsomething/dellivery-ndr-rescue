import asyncio
import json

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app import main
from app.db import Base
from app.models import Conversation, NDREvent, Shipment


class Unserviceable:
    async def pincode(self, pin):
        return {"valid": True, "serviceable": False}


def test_unserviceable_pincode_is_never_offered_for_confirmation(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path}/p.db")
    Base.metadata.create_all(engine)
    main.app.state.tms = Unserviceable()
    with Session(engine) as db:
        db.add(Shipment(awb="P1", brand="B", status="NDR", payment_mode="COD", cod_amount=1))
        event = NDREvent(event_id="E1", awb="P1", failure_reason="ADDRESS_ISSUE")
        db.add(event)
        db.flush()
        conversation = Conversation(ndr_event_id=event.id, awb="P1")
        db.add(conversation)
        db.commit()
        text = "Wrong address. It is 12 MG Road, near City Mall, 999999"
        out = asyncio.run(main.receive_customer_message(
            conversation.id, main.MessageRequest(text=text), db))
        assert "can't deliver to that pincode" in out["reply"]
        assert "pincode" not in json.loads(conversation.pending_details or "{}")
