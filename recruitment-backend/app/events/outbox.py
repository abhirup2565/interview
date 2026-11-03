from typing import Any

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.events.contracts import EventEnvelope
from app.models.events.outbox_event import OutboxEvent


def record_event(
    db: Session,
    event_type: str,
    aggregate_type: str,
    aggregate_id: str | int,
    payload: BaseModel | dict[str, Any],
) -> OutboxEvent:
    """Add an event to the outbox in the *current* session.

    Call it inside the same `with transaction(db):` block as the change it
    describes: both are committed together, or neither is.
    """
    data = payload.model_dump(mode="json") if isinstance(payload, BaseModel) else payload
    envelope = EventEnvelope(event_type=event_type, payload=data)
    row = OutboxEvent(
        event_id=envelope.event_id,
        event_type=event_type,
        aggregate_type=aggregate_type,
        aggregate_id=str(aggregate_id),
        payload=envelope.model_dump(mode="json"),
    )
    row.set_audit_mixin_on_create()
    db.add(row)
    return row
