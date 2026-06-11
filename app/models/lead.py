import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, String, Text, Integer, Enum, DateTime, ForeignKey, Index
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.database import Base


class LeadStatus(str, enum.Enum):
    NEW = "new"
    CONTACTED = "contacted"
    QUALIFIED = "qualified"
    PROPOSAL_SENT = "proposal_sent"
    WON = "won"
    LOST = "lost"


class EnrichmentStatus(str, enum.Enum):
    """Lifecycle of the background Groq enrichment job for a lead."""

    PENDING = "pending"
    PROCESSING = "processing"
    DONE = "done"
    FAILED = "failed"


# Valid forward transitions only
STATUS_TRANSITIONS: dict[LeadStatus, list[LeadStatus]] = {
    LeadStatus.NEW: [LeadStatus.CONTACTED],
    LeadStatus.CONTACTED: [LeadStatus.QUALIFIED],
    LeadStatus.QUALIFIED: [LeadStatus.PROPOSAL_SENT],
    LeadStatus.PROPOSAL_SENT: [LeadStatus.WON, LeadStatus.LOST],
    LeadStatus.WON: [],
    LeadStatus.LOST: [],
}


class Lead(Base):
    """A prospective restaurant client moving through the sales pipeline."""

    __tablename__ = "leads"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    first_name = Column(String(100), nullable=False)
    last_name = Column(String(100), nullable=False)
    email = Column(String(255), unique=True, nullable=False, index=True)
    phone = Column(String(30), nullable=True)
    company = Column(String(150), nullable=True)
    status = Column(
        Enum(LeadStatus, name="leadstatus", values_callable=lambda e: [m.value for m in e]),
        nullable=False,
        default=LeadStatus.NEW,
    )
    notes = Column(Text, nullable=True)

    # Optional link to a converted customer account.
    customer_id = Column(UUID(as_uuid=True), ForeignKey("customers.id", ondelete="SET NULL"), nullable=True)

    # Populated asynchronously by the Groq enrichment worker.
    score = Column(Integer, nullable=True)
    enrichment_summary = Column(Text, nullable=True)
    enrichment_status = Column(
        Enum(EnrichmentStatus, name="enrichmentstatus",
             values_callable=lambda e: [m.value for m in e]),
        nullable=False,
        default=EnrichmentStatus.PENDING,
    )

    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

    customer = relationship("Customer")

    __table_args__ = (
        Index("ix_leads_status", "status"),
    )
