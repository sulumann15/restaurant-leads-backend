from typing import Optional
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.event import AgentEvent


def list_events(db: Session, lead_id: Optional[UUID], limit: int) -> list[AgentEvent]:
    query = db.query(AgentEvent)
    if lead_id is not None:
        query = query.filter(AgentEvent.lead_id == lead_id)
    return query.order_by(AgentEvent.created_at.desc()).limit(limit).all()
