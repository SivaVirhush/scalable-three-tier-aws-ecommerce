from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Response
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import delete, select
from sqlalchemy.orm import noload

from app.core.config import settings
from app.core.query import paginated, require
from app.core.schemas import AddressIn, Code, Limit, ORM, OrderState, Page, PageResult, delivery_url
from app.core.security import Admin, Customer
from app.db.models import CartItem, CouponRedemption, Order, OrderItem, OrderStatus
from app.db.session import DB
from app.modules.cart import cart_items, check_quantity, find_cart, totals
from app.modules.coupons import discount_for
from app.modules.inventory import lock_variants, move
from app.modules.payments import PaymentMethod, PaymentOut, start_payment
from app.modules.users import own_address

router = APIRouter(tags=["Orders"])
transitions = {
    "confirmed": {"processing", "cancelled"},
    "processing": {"shipped", "cancelled"},
    "shipped": {"delivered"},
    "delivered": set(),
    "cancelled": set(),
}


class Checkout(BaseModel):
    address_id: int | None = Field(default=None, gt=0)
    shipping_address: AddressIn | None = None
    coupon: Code | None = None
    payment_method: PaymentMethod = "pay_on_delivery"
    quoted_total: int | None = Field(default=None, ge=0, le=9_007_199_254_740_991)

    @model_validator(mode="after")
    def choose_address(self):
        if (self.address_id is None) == (self.shipping_address is None):
            raise ValueError("Choose a saved address or enter a shipping address.")
        return self


class Quote(BaseModel):
    currency: str
    subtotal: int
    item_discount: int
    coupon_discount: int
    shipping: int
    total: int
    coupon_code: str | None


class ItemOut(ORM):
    id: int
    name: str
    sku: str
    variant_label: str
    image: str
    quantity: int
    list_price: int
    unit_price: int


class StatusOut(ORM):
    status: OrderState
    note: str
    created_at: datetime


class OrderSummary(Quote, ORM):
    id: int
    status: OrderState
    created_at: datetime


class OrderOut(OrderSummary):
    user_id: int
    shipping_address: AddressIn
    items: list[ItemOut]
    history: list[StatusOut]
    payments: list[PaymentOut]


class StatusUpdate(BaseModel):
    status: OrderState
    note: str = Field(default="", max_length=400)


def summary_query():
    return select(Order).options(noload(Order.items), noload(Order.history), noload(Order.payments))


def order_view(order):
    result = OrderOut.model_validate(order)
    for item in result.items:
        item.image = delivery_url(item.image)
    return result


def shipping_address(db, user_id, data):
    if data.address_id is None:
        return data.shipping_address
    return AddressIn.model_validate(own_address(db, user_id, data.address_id), from_attributes=True)


def prepare_quote(db, user_id, data, lines, lock=False):
    if not lines:
        raise HTTPException(409, "Your shopping bag is empty.")
    for line in lines:
        check_quantity(line.variant, line.quantity)
    amounts = totals(lines)
    coupon, coupon_discount = discount_for(db, data.coupon, user_id, amounts["total"], lock=lock)
    config = settings()
    shipping = 0 if amounts["total"] >= config.free_shipping_minimum else config.shipping_fee
    quote = Quote(currency=config.store_currency, subtotal=amounts["subtotal"],
                  item_discount=amounts["item_discount"], coupon_discount=coupon_discount,
                  shipping=shipping, total=amounts["total"] - coupon_discount + shipping,
                  coupon_code=coupon.code if coupon else None)
    return quote, coupon


@router.post("/orders/preview", response_model=Quote)
def preview(data: Checkout, db: DB, user: Customer):
    shipping_address(db, user.id, data)
    cart = find_cart(db, user.id)
    return prepare_quote(db, user.id, data, cart_items(db, cart.id))[0]


@router.post("/orders", response_model=OrderOut, status_code=201)
def create_order(
    data: Checkout, db: DB, user: Customer, response: Response,
    idempotency_key: Annotated[str, Header(min_length=8, max_length=80, pattern=r"^[A-Za-z0-9-]+$")],
):
    cart = find_cart(db, user.id, lock=True)
    previous = db.scalar(select(Order).where(Order.user_id == user.id, Order.idempotency_key == idempotency_key))
    if previous:
        response.status_code = 200
        return order_view(previous)
    address = shipping_address(db, user.id, data)
    lines = cart_items(db, cart.id)
    lock_variants(db, [line.variant_id for line in lines])
    quote, coupon = prepare_quote(db, user.id, data, lines, lock=True)
    if data.quoted_total is not None and quote.total != data.quoted_total:
        raise HTTPException(409, "The order total changed. Review the updated total before placing your order.")
    order = Order(user_id=user.id, idempotency_key=idempotency_key,
                  shipping_address=address.model_dump(), **quote.model_dump())
    db.add(order)
    db.flush()
    for line in lines:
        variant = line.variant
        product = variant.product
        db.add(OrderItem(
            order_id=order.id, variant_id=variant.id, name=product.name, sku=variant.sku,
            variant_label=variant.label, image=product.images[0].path if product.images else "",
            quantity=line.quantity, list_price=variant.price, unit_price=variant.effective_price,
        ))
        move(db, variant, -line.quantity, "Order placed", user.id, order.id)
    if coupon:
        db.add(CouponRedemption(coupon_id=coupon.id, user_id=user.id, order_id=order.id))
    db.add(OrderStatus(order_id=order.id, actor_id=user.id, status="confirmed", note="Order placed."))
    db.add(start_payment(order, data.payment_method))
    db.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
    db.commit()
    return order_view(order)


@router.get("/orders", response_model=PageResult[OrderSummary])
def own_orders(db: DB, user: Customer, page: Page = 1, limit: Limit = 12):
    return paginated(db, summary_query().where(Order.user_id == user.id).order_by(Order.id.desc()), page, limit)


@router.get("/orders/{order_id}", response_model=OrderOut)
def own_order(order_id: int, db: DB, user: Customer):
    return order_view(require(db.scalar(select(Order).where(Order.id == order_id, Order.user_id == user.id)), "Order"))


@router.get("/admin/orders", response_model=PageResult[OrderSummary])
def admin_orders(db: DB, user: Admin, page: Page = 1, limit: Limit = 25, status: OrderState | None = None):
    query = summary_query().order_by(Order.id.desc())
    if status:
        query = query.where(Order.status == status)
    return paginated(db, query, page, limit)


@router.get("/admin/orders/{order_id}", response_model=OrderOut)
def admin_order(order_id: int, db: DB, user: Admin):
    return order_view(require(db.get(Order, order_id), "Order"))


@router.patch("/admin/orders/{order_id}/status", response_model=OrderOut)
def set_order_status(order_id: int, data: StatusUpdate, db: DB, user: Admin):
    order = require(db.scalar(select(Order).where(Order.id == order_id).with_for_update()), "Order")
    if data.status == order.status:
        return order_view(order)
    if data.status not in transitions[order.status]:
        raise HTTPException(409, "This order status change is not allowed.")
    if data.status == "cancelled":
        variants = lock_variants(db, [item.variant_id for item in order.items])
        for item in order.items:
            move(db, variants[item.variant_id], item.quantity, "Order cancelled", user.id, order.id)
        for payment in order.payments:
            if payment.status == "pending":
                payment.status = "voided"
    order.status = data.status
    db.add(OrderStatus(order_id=order.id, actor_id=user.id, status=order.status, note=data.note.strip()))
    db.commit()
    return order_view(order)
