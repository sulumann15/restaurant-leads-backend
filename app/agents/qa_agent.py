"""Agent 3 — QA / review (the guardrail gate).

Reads the drafted email from the shared store and reviews it in two passes:

1. Deterministic rule checks (length, banned phrases, required personalization,
   presence of a call to action). These are non-negotiable and run first.
2. An LLM-as-judge pass that scores quality/relevance/tone and returns a verdict.

A draft is APPROVED only if the rules pass AND the judge score clears the
threshold AND the judge approves. Otherwise it is sent back to the outreach
writer for a redraft — but only while ``attempts < agent_max_attempts``. Once
that cap is hit the lead is routed to ``needs_human`` instead, so the agents can
never loop or publish unchecked.
"""
import logging
import re
from uuid import UUID

from app.agents.common import (
    RateLimitExceeded, call_groq_json, get_or_create_draft, log_event, mark_failed, set_status,
)
from app.config import settings
from app.database import SessionLocal
from app.models.lead import Lead
from app.models.outreach import PipelineStatus

logger = logging.getLogger(__name__)

# Phrases that make outreach feel spammy or make unverifiable promises.
BANNED_PHRASES = [
    "guarantee", "guaranteed", "100%", "risk-free", "risk free", "act now",
    "no risk", "free money", "click here", "buy now", "limited time only",
]

# Lightweight CTA detection — the email must invite a next step.
CTA_PATTERNS = [
    "call", "demo", "meeting", "chat", "connect", "schedule", "book",
    "available", "reply", "talk", "show you", "walk you", "15 minutes", "quick",
]

JUDGE_SYSTEM_PROMPT = (
    "You are a strict sales-enablement QA reviewer. You are given a cold-outreach "
    "email written to a restaurant prospect. Rate it 0-100 on personalization, "
    "clarity, professional tone, and whether it has a clear low-pressure call to "
    "action. Reject anything generic, pushy, spammy, or that makes unverifiable "
    "claims. Respond with ONLY a JSON object of the form "
    '{"score": <int 0-100>, "approve": <true|false>, '
    '"feedback": "<one or two sentences of specific, actionable feedback>"}.'
)


def _rule_checks(lead: Lead, subject: str, body: str) -> list[str]:
    """Return a list of guardrail violations (empty == passes)."""
    failures: list[str] = []
    text = f"{subject}\n{body}".strip()
    low = text.lower()

    if not body.strip():
        failures.append("empty email body")
        return failures
    if len(body) > settings.outreach_max_chars:
        failures.append(f"body exceeds {settings.outreach_max_chars} chars")

    hits = [p for p in BANNED_PHRASES if p in low]
    if hits:
        failures.append(f"contains banned phrase(s): {', '.join(hits)}")

    # Must personalize: reference the prospect's name or restaurant.
    refs = [lead.first_name.lower()]
    if lead.company:
        refs.append(lead.company.lower())
    if not any(r and r in low for r in refs):
        failures.append("does not mention the prospect's name or restaurant")

    # Must contain a call to action.
    if not any(re.search(r"\b" + re.escape(p), low) for p in CTA_PATTERNS):
        failures.append("no clear call to action")

    return failures


def run_qa(lead_id: str) -> None:
    """RQ entrypoint: review the draft, then approve / redraft / escalate."""
    db = SessionLocal()
    try:
        uid = UUID(lead_id)
        lead = db.query(Lead).filter(Lead.id == uid).first()
        if lead is None:
            logger.warning("run_qa: lead %s not found", lead_id)
            return

        draft = get_or_create_draft(db, uid)
        set_status(db, draft, PipelineStatus.REVIEWING)
        log_event(db, uid, "qa", "Reviewing draft against guardrails…")

        subject = draft.draft_subject or ""
        body = draft.draft_message or ""

        # --- Pass 1: deterministic guardrails ---
        rule_failures = _rule_checks(lead, subject, body)

        # --- Pass 2: LLM-as-judge ---
        judge_score = 0
        judge_approve = False
        judge_feedback = ""
        try:
            verdict = call_groq_json(
                JUDGE_SYSTEM_PROMPT,
                f"Subject: {subject}\n\nBody:\n{body}",
            )
            judge_score = max(0, min(100, int(verdict.get("score", 0))))
            judge_approve = bool(verdict.get("approve", False))
            judge_feedback = str(verdict.get("feedback", "")).strip()
        except RateLimitExceeded:
            raise
        except Exception:
            logger.exception("QA judge call failed for lead %s", lead_id)
            judge_feedback = "automated judge unavailable"

        approved = (
            not rule_failures
            and judge_approve
            and judge_score >= settings.qa_pass_threshold
        )

        draft.qa_score = judge_score
        draft.qa_approved = approved
        feedback_bits = []
        if rule_failures:
            feedback_bits.append("Guardrail issues: " + "; ".join(rule_failures))
        if judge_feedback:
            feedback_bits.append(judge_feedback)
        draft.qa_feedback = " ".join(feedback_bits) or None

        if approved:
            set_status(db, draft, PipelineStatus.APPROVED)
            log_event(
                db, uid, "qa",
                f"APPROVED (QA score {judge_score}/100). Outreach ready to send.",
            )
            return

        # Rejected. Decide between a redraft and escalation to a human.
        reason = draft.qa_feedback or "did not meet quality bar"
        if draft.attempts < settings.agent_max_attempts:
            db.commit()  # persist qa fields
            log_event(
                db, uid, "qa",
                f"REJECTED (score {judge_score}/100, attempt {draft.attempts}/"
                f"{settings.agent_max_attempts}): {reason}. Sending back for redraft.",
                level="warn",
            )
            from app.queue import agents_queue
            agents_queue.enqueue("app.agents.outreach_agent.run_outreach", lead_id)
        else:
            set_status(db, draft, PipelineStatus.NEEDS_HUMAN)
            log_event(
                db, uid, "qa",
                f"REJECTED after {draft.attempts} attempts: {reason}. "
                f"Escalated to NEEDS_HUMAN (guardrail: max attempts reached).",
                level="warn",
            )

    except RateLimitExceeded as exc:
        mark_failed(db, UUID(lead_id), "qa", str(exc))
    except Exception as exc:
        logger.exception("QA review failed for lead %s", lead_id)
        mark_failed(db, UUID(lead_id), "qa", f"QA error: {exc}")
    finally:
        db.close()
