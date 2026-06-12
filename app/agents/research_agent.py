"""Agent 1 — Research & scoring.

Reads a lead from the DB, asks Groq to score the prospect 0-100 and write a
short research summary a sales rep can act on, writes that to the shared
``outreach_drafts`` row (and keeps the legacy ``lead`` enrichment fields in
sync), then hands off to the outreach writer.
"""
import logging
from uuid import UUID

from app.agents.common import (
    RateLimitExceeded, call_groq_json, get_or_create_draft, log_event, mark_failed, set_status,
)
from app.database import SessionLocal
from app.models.lead import Lead, EnrichmentStatus
from app.models.outreach import PipelineStatus

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "You are a B2B sales research analyst for a company that sells software to "
    "restaurants (POS, online ordering, loyalty, analytics). Given a prospective "
    "lead, assess how promising they are and what angle a sales rep should take. "
    "Score them 0 (poor fit) to 100 (excellent fit) based on the signals in the "
    "notes (number of locations, urgency, budget, competitor renewal, etc.). "
    "Respond with ONLY a valid JSON object of the form "
    '{"score": <int 0-100>, "summary": "<text>"} where summary is ONE to TWO '
    "sentences covering fit, key signals, and the recommended outreach angle. "
    "The summary MUST be a single double-quoted JSON string with any internal "
    "quotes escaped."
)


def _user_prompt(lead: Lead) -> str:
    return (
        f"Lead details:\n"
        f"- Name: {lead.first_name} {lead.last_name}\n"
        f"- Company / restaurant: {lead.company or 'unknown'}\n"
        f"- Email: {lead.email}\n"
        f"- Phone: {lead.phone or 'unknown'}\n"
        f"- Pipeline status: {lead.status.value}\n"
        f"- Notes: {lead.notes or 'none'}\n"
    )


def run_research(lead_id: str) -> None:
    """RQ entrypoint: research + score one lead, then enqueue the outreach writer."""
    db = SessionLocal()
    try:
        uid = UUID(lead_id)
        lead = db.query(Lead).filter(Lead.id == uid).first()
        if lead is None:
            logger.warning("run_research: lead %s not found", lead_id)
            return

        draft = get_or_create_draft(db, uid)
        set_status(db, draft, PipelineStatus.RESEARCHING)
        log_event(db, uid, "research", f"Researching {lead.company or lead.first_name}…")

        lead.enrichment_status = EnrichmentStatus.PROCESSING
        db.commit()

        payload = call_groq_json(SYSTEM_PROMPT, _user_prompt(lead))
        score = max(0, min(100, int(payload["score"])))
        summary = str(payload["summary"]).strip()

        # Write to the shared store...
        draft.research_score = score
        draft.research_summary = summary
        # ...and keep the legacy lead enrichment fields populated (backward compat).
        lead.score = score
        lead.enrichment_summary = summary
        lead.enrichment_status = EnrichmentStatus.DONE
        db.commit()

        log_event(db, uid, "research", f"Scored {score}/100. Handing off to outreach writer.")

        from app.queue import agents_queue
        agents_queue.enqueue("app.agents.outreach_agent.run_outreach", lead_id)

    except RateLimitExceeded as exc:
        mark_failed(db, UUID(lead_id), "research", str(exc))
    except Exception as exc:
        logger.exception("Research failed for lead %s", lead_id)
        mark_failed(db, UUID(lead_id), "research", f"Research error: {exc}")
    finally:
        db.close()
