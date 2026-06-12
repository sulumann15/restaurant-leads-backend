from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.dependencies import get_db
from app.schemas.event import AgentEventResponse
from app.services import event_service

router = APIRouter(tags=["events"])


@router.get("/events", response_model=list[AgentEventResponse])
def list_events(
    lead_id: Optional[UUID] = Query(None, description="Filter to one lead"),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    """Recent agent/scheduler activity, newest first (the live feed)."""
    return event_service.list_events(db, lead_id=lead_id, limit=limit)
