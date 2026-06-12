"""multi-agent pipeline: outreach_drafts, agent_events

Revision ID: 0002
Revises: 0001
Create Date: 2026-06-12
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

# create_type=False: created explicitly in upgrade() with checkfirst so
# create_table does not emit a second CREATE TYPE (see 0001 for the rationale).
pipeline_status = postgresql.ENUM(
    "queued", "researching", "drafting", "reviewing", "approved", "needs_human", "failed",
    name="pipelinestatus", create_type=False,
)


def upgrade() -> None:
    pipeline_status.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "outreach_drafts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("lead_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("leads.id", ondelete="CASCADE"), nullable=False),
        sa.Column("pipeline_status", pipeline_status, nullable=False, server_default="queued"),
        sa.Column("research_summary", sa.Text, nullable=True),
        sa.Column("research_score", sa.Integer, nullable=True),
        sa.Column("draft_subject", sa.String(200), nullable=True),
        sa.Column("draft_message", sa.Text, nullable=True),
        sa.Column("qa_approved", sa.Boolean, nullable=True),
        sa.Column("qa_score", sa.Integer, nullable=True),
        sa.Column("qa_feedback", sa.Text, nullable=True),
        sa.Column("attempts", sa.Integer, nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_outreach_drafts_lead_id", "outreach_drafts", ["lead_id"], unique=True)

    op.create_table(
        "agent_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("lead_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("leads.id", ondelete="CASCADE"), nullable=True),
        sa.Column("agent", sa.String(40), nullable=False),
        sa.Column("level", sa.String(10), nullable=False, server_default="info"),
        sa.Column("message", sa.Text, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_agent_events_lead_id", "agent_events", ["lead_id"])
    op.create_index("ix_agent_events_created_at", "agent_events", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_agent_events_created_at", table_name="agent_events")
    op.drop_index("ix_agent_events_lead_id", table_name="agent_events")
    op.drop_table("agent_events")
    op.drop_index("ix_outreach_drafts_lead_id", table_name="outreach_drafts")
    op.drop_table("outreach_drafts")
    pipeline_status.drop(op.get_bind(), checkfirst=True)
