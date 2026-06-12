from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel


class AgentEventResponse(BaseModel):
    id: UUID
    lead_id: Optional[UUID]
    agent: str
    level: str
    message: str
    created_at: datetime

    model_config = {"from_attributes": True}
