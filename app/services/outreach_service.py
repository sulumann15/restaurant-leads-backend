from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.lead import Lead
from app.models.outreach import OutreachDraft, PipelineStatus
from app.schemas.outreach import OutreachListItem
from app.services import lead_service


def get_for_lead(db: Session, lead_id: UUID) -> OutreachDraft:
    draft = db.query(OutreachDraft).filter(OutreachDraft.lead_id == lead_id).first()
    if not draft:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No outreach draft for lead '{lead_id}' yet.",
        )
    return draft


def list_all(db: Session, page: int, limit: int) -> list[OutreachListItem]:
    skip = (page - 1) * limit
    rows = (
        db.query(OutreachDraft, Lead)
        .join(Lead, OutreachDraft.lead_id == Lead.id)
        .order_by(OutreachDraft.updated_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return [
        OutreachListItem(
            lead_id=lead.id,
            lead_name=f"{lead.first_name} {lead.last_name}",
            company=lead.company,
            pipeline_status=draft.pipeline_status,
            research_score=draft.research_score,
            qa_score=draft.qa_score,
            qa_approved=draft.qa_approved,
            attempts=draft.attempts,
            draft_subject=draft.draft_subject,
            updated_at=draft.updated_at,
        )
        for draft, lead in rows
    ]


def run_pipeline(db: Session, lead_id: UUID) -> OutreachDraft:
    """Manually (re)trigger the multi-agent pipeline for a lead.

    Resets the shared draft to ``queued`` (clearing the attempt counter and prior
    QA feedback so a fresh run isn't blocked by the guardrail cap) and enqueues
    the research agent.
    """
    lead = lead_service.get_one(db, lead_id)  # 404s if the lead doesn't exist

    draft = db.query(OutreachDraft).filter(OutreachDraft.lead_id == lead_id).first()
    if draft is None:
        draft = OutreachDraft(lead_id=lead_id)
        db.add(draft)
    draft.pipeline_status = PipelineStatus.QUEUED
    draft.attempts = 0
    draft.qa_feedback = None
    db.commit()
    db.refresh(draft)

    lead_service.enqueue_pipeline(lead.id)
    return draft
