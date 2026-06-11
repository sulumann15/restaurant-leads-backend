from datetime import datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field


class OrderCreate(BaseModel):
    customer_id: UUID
    total_amount: Decimal = Field(..., gt=0, max_digits=10, decimal_places=2)
    item_count: int = Field(1, ge=1)
    status: str = Field("placed", max_length=30)


class OrderResponse(BaseModel):
    id: UUID
    customer_id: UUID
    total_amount: Decimal
    item_count: int
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}
