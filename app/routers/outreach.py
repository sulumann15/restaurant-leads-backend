from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.dependencies import get_db
from app.schemas.outreach import OutreachDraftResponse, OutreachListItem
from app.services import outreach_service

router = APIRouter(tags=["outreach"])


@router.get("/outreach", response_model=list[OutreachListItem])
def list_outreach(
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    return outreach_service.list_all(db, page=page, limit=limit)


@router.get("/leads/{lead_id}/outreach", response_model=OutreachDraftResponse)
def get_lead_outreach(lead_id: UUID, db: Session = Depends(get_db)):
    return outreach_service.get_for_lead(db, lead_id)


@router.post("/leads/{lead_id}/run-pipeline", response_model=OutreachDraftResponse, status_code=202)
def run_lead_pipeline(lead_id: UUID, db: Session = Depends(get_db)):
    """Manually (re)trigger the multi-agent outreach pipeline for a lead."""
    return outreach_service.run_pipeline(db, lead_id)
