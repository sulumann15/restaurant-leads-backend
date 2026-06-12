"""Agent 2 — Outreach writer.

Reads the research summary + score (and any prior QA feedback) from the shared
``outreach_drafts`` row, asks Groq to write a tailored cold-outreach email
(subject + body), enforces the length guardrail, increments the attempt counter,
and hands off to the QA agent.
"""
import logging
from uuid import UUID

from app.agents.common import (
    RateLimitExceeded, call_groq_json, get_or_create_draft, log_event, mark_failed, set_status,
)
from app.config import settings
from app.database import SessionLocal
from app.models.lead import Lead
from app.models.outreach import PipelineStatus

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "You are a sales development rep writing a first cold-outreach email to a "
    "restaurant prospect on behalf of a company that sells restaurant software "
    "(POS, online ordering, loyalty, analytics). Write a concise, personalized, "
    "professional email that references the prospect's specific situation and ends "
    "with a clear, low-friction call to action (a short call or demo). "
    "Rules: keep the body under {max_chars} characters; do NOT make unverifiable "
    "claims, guarantees, or use spammy language (no 'guarantee', '100%', "
    "'risk-free', 'act now'); address the prospect by name; mention the "
    "restaurant by name. Respond with ONLY a JSON object of the form "
    '{{"subject": "<short subject line>", "body": "<email body, plain text with '
    'line breaks>"}}.'
)


def _user_prompt(lead: Lead, summary: str, score: int, feedback: str | None) -> str:
    parts = [
        f"Prospect: {lead.first_name} {lead.last_name}",
        f"Restaurant: {lead.company or 'their restaurant'}",
        f"Research summary: {summary or 'n/a'}",
        f"Fit score: {score if score is not None else 'n/a'}/100",
        f"Original notes: {lead.notes or 'none'}",
    ]
    if feedback:
        parts.append(
            "\nThe previous draft was REJECTED by QA review. Address this feedback "
            f"and rewrite the email: {feedback}"
        )
    return "\n".join(parts)


def run_outreach(lead_id: str) -> None:
    """RQ entrypoint: draft the outreach email, then enqueue QA review."""
    db = SessionLocal()
    try:
        uid = UUID(lead_id)
        lead = db.query(Lead).filter(Lead.id == uid).first()
        if lead is None:
            logger.warning("run_outreach: lead %s not found", lead_id)
            return

        draft = get_or_create_draft(db, uid)
        set_status(db, draft, PipelineStatus.DRAFTING)
        attempt_label = "Redrafting" if draft.attempts > 0 else "Drafting"
        log_event(db, uid, "outreach", f"{attempt_label} outreach email (attempt {draft.attempts + 1})…")

        system = SYSTEM_PROMPT.format(max_chars=settings.outreach_max_chars)
        payload = call_groq_json(
            system,
            _user_prompt(lead, draft.research_summary, draft.research_score, draft.qa_feedback),
        )
        subject = str(payload.get("subject", "")).strip()[:200]
        body = str(payload.get("body", "")).strip()

        # Guardrail: hard length cap on the generated message.
        if len(body) > settings.outreach_max_chars:
            body = body[: settings.outreach_max_chars].rstrip() + "…"

        draft.draft_subject = subject
        draft.draft_message = body
        draft.attempts += 1
        db.commit()

        log_event(db, uid, "outreach", "Draft ready. Handing off to QA review.")

        from app.queue import agents_queue
        agents_queue.enqueue("app.agents.qa_agent.run_qa", lead_id)

    except RateLimitExceeded as exc:
        mark_failed(db, UUID(lead_id), "outreach", str(exc))
    except Exception as exc:
        logger.exception("Outreach drafting failed for lead %s", lead_id)
        mark_failed(db, UUID(lead_id), "outreach", f"Outreach error: {exc}")
    finally:
        db.close()
