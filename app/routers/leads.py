from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.dependencies import get_db
from app.models.lead import LeadStatus
from app.schemas.lead import LeadCreate, LeadUpdate, LeadResponse
from app.services import lead_service

router = APIRouter(prefix="/leads", tags=["leads"])


@router.post("", response_model=LeadResponse, status_code=201)
def create_lead(lead_in: LeadCreate, db: Session = Depends(get_db)):
    return lead_service.create(db, lead_in)


@router.get("", response_model=list[LeadResponse])
def list_leads(
    status: Optional[LeadStatus] = Query(None, description="Filter by pipeline status"),
    page: int = Query(1, ge=1, description="Page number"),
    limit: int = Query(20, ge=1, le=100, description="Results per page"),
    db: Session = Depends(get_db),
):
    return lead_service.get_all(db, lead_status=status, page=page, limit=limit)


@router.get("/{lead_id}", response_model=LeadResponse)
def get_lead(lead_id: UUID, db: Session = Depends(get_db)):
    return lead_service.get_one(db, lead_id)


@router.put("/{lead_id}", response_model=LeadResponse)
def replace_lead(lead_id: UUID, lead_in: LeadUpdate, db: Session = Depends(get_db)):
    return lead_service.update(db, lead_id, lead_in, partial=False)


@router.patch("/{lead_id}", response_model=LeadResponse)
def patch_lead(lead_id: UUID, lead_in: LeadUpdate, db: Session = Depends(get_db)):
    return lead_service.update(db, lead_id, lead_in, partial=True)
