from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.dependencies import get_db
from app.schemas.stats import StatsResponse
from app.services import stats_service

router = APIRouter(tags=["stats"])


@router.get("/stats", response_model=StatsResponse)
def get_stats(db: Session = Depends(get_db)):
    """Dashboard counts: pipeline funnel, approvals, escalations, Groq usage."""
    return stats_service.get_stats(db)
