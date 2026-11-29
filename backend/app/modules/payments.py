from datetime import datetime
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from app.core.query import require
from app.core.schemas import ORM
from app.core.security import Admin, now
from app.db.models import Order, Payment
from app.db.session import DB

router = APIRouter(tags=["Payments"])
PaymentMethod = Literal["pay_on_delivery"]
PaymentState = Literal["pending", "paid", "voided"]


class PaymentOption(BaseModel):
    id: PaymentMethod
    label: str


class PaymentOut(ORM):
    id: int
    method: PaymentMethod
    status: PaymentState
    amount: int
    currency: str
    paid_at: datetime | None


class PaymentUpdate(BaseModel):
    status: Literal["paid"]


@router.get("/payments/methods", response_model=list[PaymentOption])
def methods():
    return [PaymentOption(id="pay_on_delivery", label="Pay on delivery")]


def start_payment(order, method):
    return Payment(order_id=order.id, method=method, status="pending", amount=order.total, currency=order.currency)


@router.patch("/admin/orders/{order_id}/payment-status", response_model=PaymentOut)
def collect(order_id: int, data: PaymentUpdate, db: DB, user: Admin):
    order = require(db.scalar(select(Order).where(Order.id == order_id).with_for_update()), "Order")
    payment = require(order.payments[0] if order.payments else None, "Payment")
    if payment.status == data.status:
        return payment
    if order.status != "delivered" or payment.status != "pending":
        raise HTTPException(409, "Payment can be recorded once a pay-on-delivery order is delivered.")
    payment.status = data.status
    payment.paid_at = now()
    db.commit()
    return payment

