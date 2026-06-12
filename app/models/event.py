import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, String, Text, DateTime, ForeignKey, Index
from sqlalchemy.dialects.postgresql import UUID

from app.database import Base


class AgentEvent(Base):
    """Append-only activity log written by the agents and the scheduler.

    Surfaced to the user as a live feed in the UI so the otherwise-invisible
    background work (and the automation heartbeat) is observable.
    """

    __tablename__ = "agent_events"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # Nullable so the scheduler can log heartbeats not tied to a single lead.
    lead_id = Column(
        UUID(as_uuid=True),
        ForeignKey("leads.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    agent = Column(String(40), nullable=False)        # research | outreach | qa | scheduler
    level = Column(String(10), nullable=False, default="info")  # info | warn | error
    message = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        Index("ix_agent_events_created_at", "created_at"),
    )
