from pydantic import BaseModel


class StatsResponse(BaseModel):
    total_leads: int
    # Pipeline funnel counts keyed by PipelineStatus value (queued, researching, ...).
    pipeline: dict[str, int]
    approved: int
    needs_human: int
    in_progress: int
    not_started: int
    groq_calls_this_hour: int
    groq_hourly_limit: int
