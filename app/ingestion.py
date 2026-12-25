
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Shipment, NDREvent, Conversation


class InvalidNDREvent(ValueError):
    pass


def validate_ndr(record: dict) -> dict:
    if not isinstance(record, dict):
        raise InvalidNDREvent("NDR record must be an object")

    required = ("ndr_id", "awb", "brand", "reason_code", "payment_mode")

    for field in required:
        if not isinstance(record.get(field), str) or not record[field].strip():
            raise InvalidNDREvent(f"Invalid or missing field: {field}")

    cod_amount = record.get("cod_amount")

    if cod_amount is not None and (
        isinstance(cod_amount, bool) or not isinstance(cod_amount, (int, float))
    ):
        raise InvalidNDREvent("Invalid COD amount")

    return {
        "event_id": record["ndr_id"].strip(),
        "awb": record["awb"].strip(),
        "brand": record["brand"].strip(),
        "failure_reason": record["reason_code"].strip(),
        "payment_mode": record["payment_mode"].strip(),
        "cod_amount": cod_amount,
    }


def ingest_ndr_record(db: Session, record: dict) -> tuple[NDREvent, Conversation, bool]:
    data = validate_ndr(record)

    # Ensure the shipment exists.
    shipment = db.get(Shipment, data["awb"])

    if shipment is None:
        try:
            with db.begin_nested():
                shipment = Shipment(
                    awb=data["awb"],
                    brand=data["brand"],
                    status="NDR",
                    payment_mode=data["payment_mode"],
                    cod_amount=data["cod_amount"],
                )
                db.add(shipment)
                db.flush()
        except IntegrityError:
            shipment = db.get(Shipment, data["awb"])

    if shipment is None:
        raise RuntimeError("Could not create or retrieve shipment")

    # Never associate an existing AWB with a different brand.
    if shipment.brand != data["brand"]:
        raise InvalidNDREvent("Shipment brand mismatch")

    # Find an already-ingested NDR event.
    event = db.scalar(
        select(NDREvent).where(NDREvent.event_id == data["event_id"])
    )

    created = False

    if event is None:
        try:
            with db.begin_nested():
                event = NDREvent(
                    event_id=data["event_id"],
                    awb=data["awb"],
                    failure_reason=data["failure_reason"],
                )
                db.add(event)
                db.flush()

            created = True

        except IntegrityError:
            event = db.scalar(
                select(NDREvent).where(NDREvent.event_id == data["event_id"])
            )

    if event is None:
        raise RuntimeError("Could not create or retrieve NDR event")

    if event.awb != data["awb"]:
        raise InvalidNDREvent("NDR event ID belongs to a different shipment")

    # Retrieve or create exactly one conversation for this NDR event.
    conversation = db.scalar(
        select(Conversation).where(
            Conversation.ndr_event_id == event.id
        )
    )

    if conversation is None:
        try:
            with db.begin_nested():
                conversation = Conversation(
                    ndr_event_id=event.id,
                    awb=data["awb"],
                )
                db.add(conversation)
                db.flush()

        except IntegrityError:
            conversation = db.scalar(
                select(Conversation).where(
                    Conversation.ndr_event_id == event.id
                )
            )

    if conversation is None:
        raise RuntimeError("Could not create or retrieve conversation")

    db.commit()

    return event, conversation, created
