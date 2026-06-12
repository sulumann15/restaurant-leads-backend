"""Shared helpers for the multi-agent outreach pipeline.

Everything the research / outreach / QA agents have in common lives here: the
Groq client wrapper (with the cost guardrails applied centrally), the activity
log writer, the shared-store accessor, and the global rate limiter.
"""
import json
import logging
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from sqlalchemy.orm import Session

from app.config import settings
from app.models.event import AgentEvent
from app.models.outreach import OutreachDraft, PipelineStatus
from app.queue import redis_conn

logger = logging.getLogger(__name__)


class RateLimitExceeded(RuntimeError):
    """Raised when the global hourly Groq budget is exhausted."""


def log_event(db: Session, lead_id: Optional[UUID], agent: str, message: str, level: str = "info") -> None:
    """Append an entry to the visible activity feed (best-effort, never fatal)."""
    try:
        db.add(AgentEvent(lead_id=lead_id, agent=agent, level=level, message=message))
        db.commit()
    except Exception:  # pragma: no cover - logging must not break the pipeline
        logger.exception("Failed to write agent event for lead %s", lead_id)
        db.rollback()
    log_fn = getattr(logger, level if level in ("info", "warning", "error") else "info")
    log_fn("[%s] lead=%s %s", agent, lead_id, message)


def get_or_create_draft(db: Session, lead_id: UUID) -> OutreachDraft:
    """Fetch the shared outreach record for a lead, creating it if absent."""
    draft = db.query(OutreachDraft).filter(OutreachDraft.lead_id == lead_id).first()
    if draft is None:
        draft = OutreachDraft(lead_id=lead_id, pipeline_status=PipelineStatus.QUEUED)
        db.add(draft)
        db.commit()
        db.refresh(draft)
    return draft


def set_status(db: Session, draft: OutreachDraft, status: PipelineStatus) -> None:
    draft.pipeline_status = status
    draft.updated_at = datetime.now(timezone.utc)
    db.commit()


def mark_failed(db: Session, lead_id: UUID, agent: str, message: str) -> None:
    """Move a lead's pipeline to FAILED and log why (best-effort)."""
    db.rollback()
    draft = db.query(OutreachDraft).filter(OutreachDraft.lead_id == lead_id).first()
    if draft is not None:
        draft.pipeline_status = PipelineStatus.FAILED
        draft.updated_at = datetime.now(timezone.utc)
        db.commit()
    log_event(db, lead_id, agent, message, level="error")


def groq_calls_this_hour() -> int:
    """Current count of Groq calls in the rolling hour window."""
    val = redis_conn.get(_rate_key())
    return int(val) if val else 0


def _rate_key() -> str:
    # One bucket per clock-hour; key expires so the window rolls forward.
    return "groq:calls:" + datetime.now(timezone.utc).strftime("%Y%m%d%H")


def enforce_rate_limit() -> None:
    """Guardrail: cap total Groq calls per hour across all agents.

    Increments the hourly counter and raises before the limit is exceeded so a
    misbehaving loop can never run up unbounded Groq cost.
    """
    key = _rate_key()
    count = redis_conn.incr(key)
    if count == 1:
        redis_conn.expire(key, 3700)  # ~1h + slack
    if count > settings.groq_hourly_limit:
        raise RateLimitExceeded(
            f"Groq hourly limit of {settings.groq_hourly_limit} reached; deferring."
        )


JSON_RETRIES = 3


def call_groq_json(system_prompt: str, user_prompt: str) -> dict:
    """Groq JSON-mode completion with the shared guardrails + retry, returning a dict.

    Applies the global rate limit and a hard ``max_tokens`` ceiling on every call.
    Groq's JSON mode occasionally emits invalid JSON (e.g. an unquoted string
    value) and rejects its own output with a 400; these are transient, so we
    retry up to ``JSON_RETRIES`` times before giving up. Raises on the final
    failure (the calling agent handles it).
    """
    if not settings.groq_api_key:
        raise RuntimeError("GROQ_API_KEY is not configured")

    from groq import Groq

    client = Groq(api_key=settings.groq_api_key)
    last_err: Exception | None = None

    for attempt in range(1, JSON_RETRIES + 1):
        enforce_rate_limit()  # each attempt is a real Groq call, so it counts
        try:
            completion = client.chat.completions.create(
                model=settings.groq_model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.3,
                max_tokens=settings.groq_max_tokens,
                response_format={"type": "json_object"},
            )
            return json.loads(completion.choices[0].message.content)
        except RateLimitExceeded:
            raise
        except Exception as err:  # invalid JSON / transient 400 -> retry
            last_err = err
            logger.warning("Groq JSON attempt %s/%s failed: %s", attempt, JSON_RETRIES, err)

    raise last_err  # type: ignore[misc]
