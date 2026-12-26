
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def new_id() -> str:
    return str(uuid.uuid4())


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Shipment(Base):
    __tablename__ = "shipments"

    awb: Mapped[str] = mapped_column(String(100), primary_key=True)
    brand: Mapped[str] = mapped_column(String(150), nullable=False)
    status: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    payment_mode: Mapped[str] = mapped_column(String(50), nullable=False)
    cod_amount: Mapped[float | None] = mapped_column(Numeric(10, 2))
    opted_out: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now,
        onupdate=utc_now, nullable=False
    )

    ndr_events: Mapped[list["NDREvent"]] = relationship(back_populates="shipment")
    conversations: Mapped[list["Conversation"]] = relationship(back_populates="shipment")
    timeline: Mapped[list["ShipmentEvent"]] = relationship(back_populates="shipment")


class NDREvent(Base):
    __tablename__ = "ndr_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    event_id: Mapped[str] = mapped_column(String(150), unique=True, nullable=False)
    awb: Mapped[str] = mapped_column(
        ForeignKey("shipments.awb"), nullable=False, index=True
    )
    failure_reason: Mapped[str] = mapped_column(String(100), nullable=False)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    processed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    shipment: Mapped["Shipment"] = relationship(back_populates="ndr_events")
    conversation: Mapped["Conversation | None"] = relationship(
    back_populates="ndr_event",
    uselist=False,
)


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)

    ndr_event_id: Mapped[str] = mapped_column(
        ForeignKey("ndr_events.id"),
        unique=True,
        nullable=False,
    )

    awb: Mapped[str] = mapped_column(
        ForeignKey("shipments.awb"), nullable=False, index=True
    )

    language: Mapped[str] = mapped_column(String(30), default="en", nullable=False)

    state: Mapped[str] = mapped_column(
        String(50), default="OPEN", nullable=False, index=True
    )
    pending_action: Mapped[str | None] = mapped_column(String(80), nullable=True)
    pending_details: Mapped[str | None] = mapped_column(Text, nullable=True)

    outcome: Mapped[str | None] = mapped_column(String(80))

    human_takeover: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )

    reminder_sent: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )

    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    execution_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    shipment: Mapped["Shipment"] = relationship(back_populates="conversations")

    ndr_event: Mapped["NDREvent"] = relationship(back_populates="conversation")

    messages: Mapped[list["Message"]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="Message.created_at",
    )

class Message(Base):
    __tablename__ = "messages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    direction: Mapped[str] = mapped_column(String(20), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    conversation: Mapped["Conversation"] = relationship(back_populates="messages")


class ShipmentEvent(Base):
    __tablename__ = "shipment_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    awb: Mapped[str] = mapped_column(
        ForeignKey("shipments.awb"), nullable=False, index=True
    )
    event_type: Mapped[str] = mapped_column(String(80), nullable=False)
    detail: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    shipment: Mapped["Shipment"] = relationship(back_populates="timeline")


class IdempotencyRecord(Base):
    __tablename__ = "idempotency_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    idempotency_key: Mapped[str] = mapped_column(
        String(128), unique=True, nullable=False
    )
    awb: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="PENDING", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class OptOut(Base):
    __tablename__ = "opt_outs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    contact_hash: Mapped[str] = mapped_column(
        String(128), unique=True, nullable=False
    )
    reason: Mapped[str] = mapped_column(String(50), default="STOP", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


Index("ix_ndr_events_received_at", NDREvent.received_at)
Index("ix_shipment_events_awb_created", ShipmentEvent.awb, ShipmentEvent.created_at)
Index("ix_messages_conversation_created", Message.conversation_id, Message.created_at)
