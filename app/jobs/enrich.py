"""Background lead enrichment.

Runs in the RQ worker process (never in the API request path). For a newly
created lead it asks Groq to score the prospect 0-100 and write a short sales
summary, then persists the result back to the lead row.
"""
import json
import logging
from uuid import UUID

from app.config import settings
from app.database import SessionLocal
from app.models.lead import Lead, EnrichmentStatus

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "You are a B2B sales analyst for a company that sells software to restaurants. "
    "Given a prospective lead, score how promising they are from 0 (poor) to 100 "
    "(excellent) and write a concise one- to two-sentence summary a sales rep can "
    "act on. Respond with ONLY a JSON object of the form "
    '{"score": <int 0-100>, "summary": "<text>"}.'
)


def _build_user_prompt(lead: Lead) -> str:
    return (
        f"Lead details:\n"
        f"- Name: {lead.first_name} {lead.last_name}\n"
        f"- Company / restaurant: {lead.company or 'unknown'}\n"
        f"- Email: {lead.email}\n"
        f"- Phone: {lead.phone or 'unknown'}\n"
        f"- Notes: {lead.notes or 'none'}\n"
    )


def _score_with_groq(lead: Lead) -> tuple[int, str]:
    """Call Groq and return (score, summary). Raises on any failure."""
    from groq import Groq

    client = Groq(api_key=settings.groq_api_key)
    completion = client.chat.completions.create(
        model=settings.groq_model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": _build_user_prompt(lead)},
        ],
        temperature=0.2,
        response_format={"type": "json_object"},
    )
    payload = json.loads(completion.choices[0].message.content)
    score = int(payload["score"])
    score = max(0, min(100, score))  # clamp to range
    summary = str(payload["summary"]).strip()
    return score, summary


def enrich_lead(lead_id: str) -> None:
    """RQ entrypoint: enrich a single lead by id."""
    db = SessionLocal()
    try:
        lead = db.query(Lead).filter(Lead.id == UUID(lead_id)).first()
        if lead is None:
            logger.warning("enrich_lead: lead %s not found", lead_id)
            return

        lead.enrichment_status = EnrichmentStatus.PROCESSING
        db.commit()

        if not settings.groq_api_key:
            raise RuntimeError("GROQ_API_KEY is not configured")

        score, summary = _score_with_groq(lead)
        lead.score = score
        lead.enrichment_summary = summary
        lead.enrichment_status = EnrichmentStatus.DONE
        db.commit()
        logger.info("Enriched lead %s -> score=%s", lead_id, score)
    except Exception:
        logger.exception("Enrichment failed for lead %s", lead_id)
        db.rollback()
        # Best-effort mark as failed.
        lead = db.query(Lead).filter(Lead.id == UUID(lead_id)).first()
        if lead is not None:
            lead.enrichment_status = EnrichmentStatus.FAILED
            db.commit()
    finally:
        db.close()
