"""Automation: the pipeline scheduler.

Runs as its own container/process. On a fixed interval it sweeps the database
for leads that have no in-flight outreach pipeline and enqueues the research
agent for them — so the whole workflow runs on a schedule, not by manual
triggering. Seeded leads and anything missed by the on-create event are picked
up here within one sweep. Every sweep also writes a heartbeat to the visible
activity feed.

A lead is (re)enqueued when:
  * it has no outreach_draft yet, or
  * its draft is in a non-active state (FAILED) and is still under the attempt cap.
Drafts that are queued/researching/drafting/reviewing/approved/needs_human are
left alone to avoid double-processing.
"""
import logging
import time

from app.agents.common import log_event
from app.config import settings
from app.database import SessionLocal
from app.models.lead import Lead
from app.models.outreach import ACTIVE_PIPELINE_STATUSES, OutreachDraft, PipelineStatus
from app.services.lead_service import enqueue_pipeline

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def sweep_once() -> int:
    """Enqueue the pipeline for every lead that needs it. Returns the count."""
    db = SessionLocal()
    enqueued = 0
    try:
        leads = db.query(Lead).all()
        drafts = {d.lead_id: d for d in db.query(OutreachDraft).all()}

        for lead in leads:
            draft = drafts.get(lead.id)
            needs_run = (
                draft is None
                or (
                    draft.pipeline_status not in ACTIVE_PIPELINE_STATUSES
                    and draft.attempts < settings.agent_max_attempts
                )
            )
            if not needs_run:
                continue

            if draft is None:
                draft = OutreachDraft(lead_id=lead.id, pipeline_status=PipelineStatus.QUEUED)
                db.add(draft)
            else:
                draft.pipeline_status = PipelineStatus.QUEUED
            db.commit()

            if enqueue_pipeline(lead.id):
                enqueued += 1
                log_event(db, lead.id, "scheduler",
                          f"Auto-enqueued outreach pipeline for {lead.company or lead.first_name}.")

        return enqueued
    finally:
        db.close()


def main() -> None:
    logger.info("Pipeline scheduler started; sweeping every %ss.", settings.pipeline_sweep_interval)
    db = SessionLocal()
    try:
        log_event(db, None, "scheduler", "Scheduler online — automated pipeline sweeps enabled.")
    finally:
        db.close()

    while True:
        try:
            count = sweep_once()
            if count:
                logger.info("Sweep enqueued %s lead(s) into the pipeline.", count)
        except Exception:
            logger.exception("Scheduler sweep failed; will retry next interval.")
        time.sleep(settings.pipeline_sweep_interval)


if __name__ == "__main__":
    main()
