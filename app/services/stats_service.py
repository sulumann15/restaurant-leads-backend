from sqlalchemy import func
from sqlalchemy.orm import Session

from app.agents.common import groq_calls_this_hour
from app.config import settings
from app.models.lead import Lead
from app.models.outreach import OutreachDraft, PipelineStatus
from app.schemas.stats import StatsResponse


def get_stats(db: Session) -> StatsResponse:
    total_leads = db.query(func.count(Lead.id)).scalar() or 0

    rows = (
        db.query(OutreachDraft.pipeline_status, func.count(OutreachDraft.id))
        .group_by(OutreachDraft.pipeline_status)
        .all()
    )
    pipeline = {s.value: 0 for s in PipelineStatus}
    for status_val, count in rows:
        key = status_val.value if hasattr(status_val, "value") else str(status_val)
        pipeline[key] = count

    drafted_total = sum(pipeline.values())
    in_progress = (
        pipeline[PipelineStatus.QUEUED.value]
        + pipeline[PipelineStatus.RESEARCHING.value]
        + pipeline[PipelineStatus.DRAFTING.value]
        + pipeline[PipelineStatus.REVIEWING.value]
    )

    return StatsResponse(
        total_leads=total_leads,
        pipeline=pipeline,
        approved=pipeline[PipelineStatus.APPROVED.value],
        needs_human=pipeline[PipelineStatus.NEEDS_HUMAN.value],
        in_progress=in_progress,
        not_started=max(0, total_leads - drafted_total),
        groq_calls_this_hour=groq_calls_this_hour(),
        groq_hourly_limit=settings.groq_hourly_limit,
    )
