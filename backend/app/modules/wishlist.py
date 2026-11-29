from fastapi import APIRouter
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert

from app.core.query import require
from app.core.schemas import ProductOut
from app.core.security import Customer
from app.db.models import Product, WishlistItem
from app.db.session import DB
from app.modules.products import product_query, product_view

router = APIRouter(prefix="/wishlist", tags=["Wishlist"])


@router.get("", response_model=list[ProductOut])
def wishlist(db: DB, user: Customer):
    query = (product_query().join(WishlistItem, WishlistItem.product_id == Product.id)
             .where(WishlistItem.user_id == user.id, Product.active.is_(True)).order_by(WishlistItem.id.desc()))
    return [product_view(*row) for row in db.execute(query)]


@router.put("/items/{product_id}", status_code=204)
def add(product_id: int, db: DB, user: Customer):
    require(db.scalar(select(Product.id).where(Product.id == product_id, Product.active.is_(True))), "Product")
    db.execute(insert(WishlistItem).values(user_id=user.id, product_id=product_id).on_conflict_do_nothing())
    db.commit()


@router.delete("/items/{product_id}", status_code=204)
def remove(product_id: int, db: DB, user: Customer):
    db.execute(delete(WishlistItem).where(WishlistItem.user_id == user.id, WishlistItem.product_id == product_id))
    db.commit()

