from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field

from app.models.lead import LeadStatus, EnrichmentStatus


class LeadCreate(BaseModel):
    first_name: str = Field(..., min_length=1, max_length=100)
    last_name: str = Field(..., min_length=1, max_length=100)
    email: EmailStr
    phone: Optional[str] = Field(None, max_length=30)
    company: Optional[str] = Field(None, max_length=150)
    notes: Optional[str] = None


class LeadUpdate(BaseModel):
    """All fields optional — used for both PUT (full) and PATCH (partial) updates."""
    first_name: Optional[str] = Field(None, min_length=1, max_length=100)
    last_name: Optional[str] = Field(None, min_length=1, max_length=100)
    email: Optional[EmailStr] = None
    phone: Optional[str] = Field(None, max_length=30)
    company: Optional[str] = Field(None, max_length=150)
    status: Optional[LeadStatus] = None
    notes: Optional[str] = None


class LeadResponse(BaseModel):
    id: UUID
    first_name: str
    last_name: str
    email: str
    phone: Optional[str]
    company: Optional[str]
    status: LeadStatus
    notes: Optional[str]
    customer_id: Optional[UUID]
    score: Optional[int]
    enrichment_summary: Optional[str]
    enrichment_status: EnrichmentStatus
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
