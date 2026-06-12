import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Column, String, Text, Integer, Boolean, Enum, DateTime, ForeignKey,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.database import Base


class PipelineStatus(str, enum.Enum):
    """Lifecycle of the multi-agent outreach pipeline for a single lead.

    The agents hand work off through this status on the shared ``outreach_drafts``
    row: research -> outreach writer -> QA review. ``approved`` is the only
    terminal *success* state and can be set only by the QA agent; ``needs_human``
    is the terminal state when the QA agent rejects a draft after the maximum
    number of redraft attempts (a guardrail against unchecked agent loops).
    """

    QUEUED = "queued"
    RESEARCHING = "researching"
    DRAFTING = "drafting"
    REVIEWING = "reviewing"
    APPROVED = "approved"
    NEEDS_HUMAN = "needs_human"
    FAILED = "failed"


# Statuses where the pipeline is mid-flight; the scheduler must not re-enqueue
# these (avoids double-processing the same lead).
ACTIVE_PIPELINE_STATUSES = {
    PipelineStatus.QUEUED,
    PipelineStatus.RESEARCHING,
    PipelineStatus.DRAFTING,
    PipelineStatus.REVIEWING,
    PipelineStatus.APPROVED,
    PipelineStatus.NEEDS_HUMAN,
}


class OutreachDraft(Base):
    """Shared data store for the multi-agent outreach pipeline (one per lead).

    Each agent reads the previous agent's output from this row and writes its
    own back — this row *is* the hand-off channel between the research, outreach,
    and QA agents.
    """

    __tablename__ = "outreach_drafts"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    lead_id = Column(
        UUID(as_uuid=True),
        ForeignKey("leads.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    pipeline_status = Column(
        Enum(PipelineStatus, name="pipelinestatus",
             values_callable=lambda e: [m.value for m in e]),
        nullable=False,
        default=PipelineStatus.QUEUED,
    )

    # --- Research agent output ---
    research_summary = Column(Text, nullable=True)
    research_score = Column(Integer, nullable=True)  # 0-100

    # --- Outreach writer agent output ---
    draft_subject = Column(String(200), nullable=True)
    draft_message = Column(Text, nullable=True)

    # --- QA agent output ---
    qa_approved = Column(Boolean, nullable=True)
    qa_score = Column(Integer, nullable=True)  # 0-100
    qa_feedback = Column(Text, nullable=True)

    # Guardrail: number of times the outreach writer has drafted for this lead.
    # The QA agent stops the redraft loop once this hits the configured cap.
    attempts = Column(Integer, nullable=False, default=0)

    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

    lead = relationship("Lead")
