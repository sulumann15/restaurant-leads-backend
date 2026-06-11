from typing import Optional
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.customer import Customer
from app.models.order import Order
from app.schemas.order import OrderCreate


def create(db: Session, order_in: OrderCreate) -> Order:
    customer = db.query(Customer).filter(Customer.id == order_in.customer_id).first()
    if not customer:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Customer '{order_in.customer_id}' does not exist.",
        )
    order = Order(**order_in.model_dump())
    db.add(order)
    db.commit()
    db.refresh(order)
    return order


def get_all(
    db: Session,
    customer_id: Optional[UUID],
    page: int,
    limit: int,
) -> list[Order]:
    query = db.query(Order)
    if customer_id is not None:
        query = query.filter(Order.customer_id == customer_id)
    skip = (page - 1) * limit
    return query.order_by(Order.created_at.desc()).offset(skip).limit(limit).all()
