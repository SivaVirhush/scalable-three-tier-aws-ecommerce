from datetime import datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core.query import paginated, require
from app.core.schemas import Limit, ORM, Page, PageResult
from app.core.security import Admin
from app.db.models import InventoryMovement, Product, Variant
from app.db.session import DB

router = APIRouter(prefix="/admin/inventory", tags=["Inventory"])


class StockAdjustment(BaseModel):
    delta: int = Field(ge=-1_000_000, le=1_000_000)
    reason: str = Field(min_length=3, max_length=180)


class MovementOut(ORM):
    id: int
    variant_id: int
    order_id: int | None
    actor_id: int | None
    delta: int
    reason: str
    created_at: datetime


class StockOut(BaseModel):
    id: int
    product_id: int
    product_name: str
    sku: str
    label: str
    stock: int
    active: bool


def lock_variants(db, identifiers):
    query = (select(Variant).where(Variant.id.in_(identifiers)).order_by(Variant.id)
             .with_for_update(of=Variant).execution_options(populate_existing=True))
    return {v.id: v for v in db.scalars(query)}


def move(db, variant, delta, reason, actor_id=None, order_id=None):
    if delta == 0 or variant.stock + delta < 0 or (order_id is None and variant.stock + delta > 1_000_000):
        raise HTTPException(409, "This inventory adjustment is outside the allowed stock range.")
    variant.stock += delta
    db.add(InventoryMovement(variant_id=variant.id, delta=delta, reason=reason,
                             actor_id=actor_id, order_id=order_id))


def stock_view(variant):
    return StockOut(id=variant.id, product_id=variant.product_id, product_name=variant.product.name,
                    sku=variant.sku, label=variant.label, stock=variant.stock,
                    active=variant.active and variant.product.active)


@router.get("", response_model=PageResult[StockOut])
def inventory(db: DB, user: Admin, page: Page = 1, limit: Limit = 25, low_stock: bool = False):
    query = select(Variant).join(Product).order_by(Product.name, Variant.id)
    if low_stock:
        query = query.where(Variant.stock <= 5, Variant.active.is_(True), Product.active.is_(True))
    return paginated(db, query, page, limit, stock_view)


@router.get("/{variant_id}/movements", response_model=PageResult[MovementOut])
def movements(variant_id: int, db: DB, user: Admin, page: Page = 1, limit: Limit = 25):
    require(db.get(Variant, variant_id), "Variant")
    query = select(InventoryMovement).where(InventoryMovement.variant_id == variant_id)
    return paginated(db, query.order_by(InventoryMovement.id.desc()), page, limit)


@router.post("/{variant_id}/adjustments", response_model=StockOut)
def adjust(variant_id: int, data: StockAdjustment, db: DB, user: Admin):
    variant = require(lock_variants(db, [variant_id]).get(variant_id), "Variant")
    move(db, variant, data.delta, data.reason.strip(), user.id)
    db.commit()
    return stock_view(variant)


@router.get("/{variant_id}", response_model=StockOut)
def variant_stock(variant_id: int, db: DB, user: Admin):
    return stock_view(require(db.get(Variant, variant_id), "Variant"))

