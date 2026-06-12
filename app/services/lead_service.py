import logging
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.lead import Lead, LeadStatus, STATUS_TRANSITIONS
from app.schemas.lead import LeadCreate, LeadUpdate

logger = logging.getLogger(__name__)


def create(db: Session, lead_in: LeadCreate) -> Lead:
    existing = db.query(Lead).filter(Lead.email == lead_in.email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"A lead with email '{lead_in.email}' already exists.",
        )

    lead = Lead(**lead_in.model_dump())
    db.add(lead)
    db.commit()
    db.refresh(lead)

    # On-create event trigger: kick off the multi-agent outreach pipeline
    # (research -> outreach writer -> QA) off the request path so the API
    # responds immediately. The scheduler sweep is the backstop for anything
    # not triggered here. Import locally so a Redis outage can't break module
    # import elsewhere, and swallow enqueue errors so the request still succeeds.
    enqueue_pipeline(lead.id)

    return lead


def enqueue_pipeline(lead_id: UUID) -> bool:
    """Create the shared draft (if needed) and enqueue the research agent.

    Used by both the on-create event and the manual re-trigger endpoint.
    Returns True if the job was enqueued.
    """
    try:
        from app.queue import agents_queue

        agents_queue.enqueue("app.agents.research_agent.run_research", str(lead_id))
        return True
    except Exception:  # pragma: no cover - enqueue failure must not break the request
        logger.exception("Failed to enqueue outreach pipeline for lead %s", lead_id)
        return False


def get_one(db: Session, lead_id: UUID) -> Lead:
    lead = db.query(Lead).filter(Lead.id == lead_id).first()
    if not lead:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Lead '{lead_id}' not found.",
        )
    return lead


def get_all(
    db: Session,
    lead_status: Optional[LeadStatus],
    page: int,
    limit: int,
) -> list[Lead]:
    query = db.query(Lead)
    if lead_status is not None:
        query = query.filter(Lead.status == lead_status)
    skip = (page - 1) * limit
    return query.order_by(Lead.created_at.desc()).offset(skip).limit(limit).all()


def update(db: Session, lead_id: UUID, lead_in: LeadUpdate, partial: bool) -> Lead:
    lead = get_one(db, lead_id)

    if partial:
        update_data = lead_in.model_dump(exclude_unset=True)
    else:
        update_data = lead_in.model_dump()
        # For a full PUT, keep the existing status if not supplied
        update_data = {k: v for k, v in update_data.items() if v is not None or k not in ("status",)}

    if "status" in update_data and update_data["status"] is not None:
        _validate_transition(lead.status, update_data["status"])

    if "email" in update_data and update_data["email"] != lead.email:
        conflict = db.query(Lead).filter(Lead.email == update_data["email"]).first()
        if conflict:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"A lead with email '{update_data['email']}' already exists.",
            )

    for field, value in update_data.items():
        setattr(lead, field, value)

    lead.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(lead)
    return lead


def _validate_transition(current: LeadStatus, next_status: LeadStatus) -> None:
    if current == next_status:
        return
    allowed = STATUS_TRANSITIONS[current]
    if next_status not in allowed:
        allowed_labels = [s.value for s in allowed] or ["none (terminal status)"]
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Cannot move from '{current.value}' to '{next_status.value}'. "
                f"Allowed next statuses: {allowed_labels}."
            ),
        )
