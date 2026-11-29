from datetime import datetime
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import AwareDatetime, BaseModel, Field, model_validator
from sqlalchemy import func, select

from app.core.config import settings
from app.core.schemas import Code, Money, ORM, PositiveMoney
from app.core.security import Customer, now
from app.db.models import Coupon, CouponRedemption, Order
from app.db.session import DB
from app.modules.cart import cart_items, find_cart, totals

router = APIRouter(prefix="/coupons", tags=["Coupons"])
store_router = APIRouter(tags=["Storefront"])


class CouponRequest(BaseModel):
    code: Code


class CouponIn(BaseModel):
    code: Code
    kind: Literal["fixed", "percent"]
    amount: PositiveMoney
    minimum: Money = 0
    starts_at: AwareDatetime | None = None
    ends_at: AwareDatetime | None = None
    max_uses: int | None = Field(default=None, ge=1, le=1_000_000)
    per_customer: int | None = Field(default=None, ge=1, le=1_000_000)
    active: bool = True

    @model_validator(mode="after")
    def validate_terms(self):
        self.code = self.code.upper()
        if self.kind == "percent" and self.amount > 100:
            raise ValueError("Percentage must be at most 100.")
        if self.starts_at and self.ends_at and self.starts_at >= self.ends_at:
            raise ValueError("End date must come after the start date.")
        return self


class CouponOut(CouponIn, ORM):
    id: int
    created_at: datetime


class CouponQuote(BaseModel):
    code: str
    discount: int


def discount_for(db, code, user_id, eligible_subtotal, lock=False):
    if not code:
        return None, 0
    query = select(Coupon).where(Coupon.code == code.upper())
    coupon = db.scalar(query.with_for_update() if lock else query)
    moment = now()
    if (not coupon or not coupon.active or (coupon.starts_at and moment < coupon.starts_at)
            or (coupon.ends_at and moment >= coupon.ends_at)):
        raise HTTPException(422, "This coupon is unavailable or expired.")
    if eligible_subtotal <= 0 or eligible_subtotal < coupon.minimum:
        raise HTTPException(422, "Your cart does not meet the coupon minimum.")
    total, personal = db.execute(
        select(func.count(), func.count().filter(CouponRedemption.user_id == user_id))
        .select_from(CouponRedemption).join(Order)
        .where(CouponRedemption.coupon_id == coupon.id, Order.status != "cancelled")
    ).one()
    if (coupon.max_uses is not None and total >= coupon.max_uses) or (
        coupon.per_customer is not None and personal >= coupon.per_customer
    ):
        raise HTTPException(422, "This coupon has reached its usage limit.")
    discount = eligible_subtotal * coupon.amount // 100 if coupon.kind == "percent" else coupon.amount
    return coupon, min(eligible_subtotal, discount)


@router.post("/validate", response_model=CouponQuote)
def validate_coupon(data: CouponRequest, db: DB, user: Customer):
    cart = find_cart(db, user.id)
    subtotal = totals(cart_items(db, cart.id))["total"]
    coupon, amount = discount_for(db, data.code, user.id, subtotal)
    return CouponQuote(code=coupon.code, discount=amount)




class PublicPromotion(BaseModel):
    code: str
    kind: Literal["fixed", "percent"]
    amount: int
    minimum: int


class StoreInfo(BaseModel):
    currency: str
    free_shipping_minimum: int
    shipping_fee: int
    promotion: PublicPromotion | None


@store_router.get("/store", response_model=StoreInfo)
def store_information(db: DB):
    config = settings()
    moment = now()
    coupon = db.scalar(select(Coupon).where(Coupon.code == "FIELD10", Coupon.active.is_(True),
                       (Coupon.starts_at.is_(None) | (Coupon.starts_at <= moment)),
                       (Coupon.ends_at.is_(None) | (Coupon.ends_at > moment))))
    promotion = None
    if coupon:
        uses = db.scalar(select(func.count()).select_from(CouponRedemption).join(Order).where(
            CouponRedemption.coupon_id == coupon.id, Order.status != "cancelled",
        )) if coupon.max_uses is not None else 0
        if coupon.max_uses is None or uses < coupon.max_uses:
            promotion = PublicPromotion(code=coupon.code, kind=coupon.kind, amount=coupon.amount,
                                        minimum=coupon.minimum)
    return StoreInfo(currency=config.store_currency, free_shipping_minimum=config.free_shipping_minimum,
                     shipping_fee=config.shipping_fee, promotion=promotion)
