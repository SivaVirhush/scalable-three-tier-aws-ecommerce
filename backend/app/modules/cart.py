from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core.config import settings
from app.core.query import require
from app.core.schemas import Quantity, delivery_url
from app.core.security import Customer
from app.db.models import Cart, CartItem, Variant
from app.db.session import DB

router = APIRouter(prefix="/cart", tags=["Cart"])


class LineIn(BaseModel):
    variant_id: int = Field(gt=0)
    quantity: Quantity


class UpdateLine(BaseModel):
    quantity: Quantity


class MergeIn(BaseModel):
    items: list[LineIn] = Field(max_length=100)


class LineOut(BaseModel):
    id: int
    variant_id: int
    name: str
    slug: str
    label: str
    image: str
    stock: int
    quantity: int
    price: int
    list_price: int
    available: bool


class CartOut(BaseModel):
    items: list[LineOut]
    subtotal: int
    item_discount: int
    total: int
    currency: str


class MergeOut(CartOut):
    skipped: list[int]


def find_cart(db, user_id, lock=False):
    query = select(Cart).where(Cart.user_id == user_id)
    return require(db.scalar(query.with_for_update() if lock else query), "Cart")


def cart_items(db, cart_id):
    return db.scalars(select(CartItem).where(CartItem.cart_id == cart_id).order_by(CartItem.id)).all()


def totals(lines):
    subtotal = sum(line.quantity * line.variant.price for line in lines)
    total = sum(line.quantity * line.variant.effective_price for line in lines)
    return {"subtotal": subtotal, "item_discount": subtotal - total, "total": total}


def view(db, cart):
    lines = cart_items(db, cart.id)
    items = []
    for line in lines:
        variant = line.variant
        product = variant.product
        items.append(LineOut(
            id=line.id, variant_id=variant.id, name=product.name, slug=product.slug, label=variant.label,
            image=delivery_url(product.images[0].path) if product.images else "",
            stock=variant.stock, quantity=line.quantity, price=variant.effective_price, list_price=variant.price,
            available=variant.active and product.active and variant.stock >= line.quantity,
        ))
    return CartOut(items=items, currency=settings().store_currency, **totals(lines))


def check_quantity(variant, quantity):
    if variant is None or not variant.active or not variant.product.active:
        raise HTTPException(409, "This item is no longer available.")
    if quantity > min(variant.stock, 99):
        raise HTTPException(409, f"Only {min(variant.stock, 99)} units are available for this item.")


def existing_line(db, cart_id, variant_id):
    return db.scalar(select(CartItem).where(CartItem.cart_id == cart_id, CartItem.variant_id == variant_id))


@router.get("", response_model=CartOut)
def read_cart(db: DB, user: Customer):
    return view(db, find_cart(db, user.id))


@router.post("/items", response_model=CartOut)
def add_line(data: LineIn, db: DB, user: Customer):
    cart = find_cart(db, user.id, lock=True)
    line = existing_line(db, cart.id, data.variant_id)
    quantity = data.quantity + (line.quantity if line else 0)
    check_quantity(db.get(Variant, data.variant_id), quantity)
    if line:
        line.quantity = quantity
    else:
        db.add(CartItem(cart_id=cart.id, **data.model_dump()))
    db.commit()
    return view(db, cart)


@router.patch("/items/{item_id}", response_model=CartOut)
def update_line(item_id: int, data: UpdateLine, db: DB, user: Customer):
    cart = find_cart(db, user.id, lock=True)
    line = require(db.scalar(select(CartItem).where(CartItem.id == item_id, CartItem.cart_id == cart.id)), "Cart item")
    check_quantity(line.variant, data.quantity)
    line.quantity = data.quantity
    db.commit()
    return view(db, cart)


@router.delete("/items/{item_id}", response_model=CartOut)
def remove_line(item_id: int, db: DB, user: Customer):
    cart = find_cart(db, user.id, lock=True)
    line = require(db.scalar(select(CartItem).where(CartItem.id == item_id, CartItem.cart_id == cart.id)), "Cart item")
    db.delete(line)
    db.commit()
    return view(db, cart)


@router.post("/merge", response_model=MergeOut)
def merge(data: MergeIn, db: DB, user: Customer):
    cart = find_cart(db, user.id, lock=True)
    skipped = []
    for incoming in data.items:
        line = existing_line(db, cart.id, incoming.variant_id)
        quantity = incoming.quantity + (line.quantity if line else 0)
        try:
            check_quantity(db.get(Variant, incoming.variant_id), quantity)
        except HTTPException:
            skipped.append(incoming.variant_id)
            continue
        if line:
            line.quantity = quantity
        else:
            db.add(CartItem(cart_id=cart.id, **incoming.model_dump()))
    db.commit()
    return MergeOut(**view(db, cart).model_dump(), skipped=skipped)

