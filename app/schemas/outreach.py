from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel

from app.models.outreach import PipelineStatus


class OutreachDraftResponse(BaseModel):
    id: UUID
    lead_id: UUID
    pipeline_status: PipelineStatus
    research_summary: Optional[str]
    research_score: Optional[int]
    draft_subject: Optional[str]
    draft_message: Optional[str]
    qa_approved: Optional[bool]
    qa_score: Optional[int]
    qa_feedback: Optional[str]
    attempts: int
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class OutreachListItem(BaseModel):
    """A draft joined with the lead basics, for the dashboard list view."""
    lead_id: UUID
    lead_name: str
    company: Optional[str]
    pipeline_status: PipelineStatus
    research_score: Optional[int]
    qa_score: Optional[int]
    qa_approved: Optional[bool]
    attempts: int
    draft_subject: Optional[str]
    updated_at: datetime
