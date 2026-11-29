from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import case, func, or_, select

from app.core.config import settings
from app.core.query import escape_search, offset, require
from app.core.schemas import CategoryOut, ImageOut, Limit, Page, PageResult, ProductOut, VariantOut, delivery_url
from app.db.models import Category, Order, OrderItem, Product, Review, Variant
from app.db.session import DB

router = APIRouter(prefix="/products", tags=["Products"])
effective = func.coalesce(Variant.sale_price, Variant.price)
ratings = (
    select(Review.product_id, func.avg(Review.rating).label("rating"), func.count().label("reviews"))
    .where(Review.status == "published").group_by(Review.product_id).subquery()
)
sold = (
    select(Variant.product_id, func.sum(OrderItem.quantity).label("units"))
    .join(OrderItem, OrderItem.variant_id == Variant.id).join(Order)
    .where(Order.status != "cancelled").group_by(Variant.product_id).subquery()
)


def product_view(product, rating=0, reviews=0, units=0, public=True, variant_ids=None):
    variants = [v for v in product.variants if v.active or not public]
    eligible = [v for v in variants if variant_ids is None or v.id in variant_ids]
    chosen = min(eligible, key=lambda v: (v.effective_price, v.id), default=None)
    images = [ImageOut.model_validate(i) for i in product.images]
    category = CategoryOut.model_validate(product.category)
    if public:
        category.image = delivery_url(category.image)
        for image in images:
            image.path = delivery_url(image.path)
    return ProductOut(
        id=product.id, name=product.name, slug=product.slug, description=product.description,
        category=category, images=images, variants=[VariantOut.model_validate(v) for v in variants],
        active=product.active, featured=product.featured, created_at=product.created_at,
        rating=round(float(rating or 0), 1), review_count=reviews or 0, popularity=units or 0,
        currency=settings().store_currency, price=chosen.effective_price if chosen else None,
        list_price=chosen.price if chosen else None, in_stock=any(v.stock > 0 and v.active for v in eligible),
    )


def product_query():
    return (select(Product, ratings.c.rating, ratings.c.reviews, sold.c.units)
            .outerjoin(ratings, ratings.c.product_id == Product.id)
            .outerjoin(sold, sold.c.product_id == Product.id))


def by_slug(db, slug):
    return require(db.scalar(select(Product).where(Product.slug == slug, Product.active.is_(True))), "Product")


@router.get("", response_model=PageResult[ProductOut])
def list_products(
    db: DB, page: Page = 1, limit: Limit = 12,
    search: Annotated[str, Query(max_length=120)] = "",
    category: Annotated[str, Query(max_length=80)] = "",
    min_price: Annotated[int | None, Query(ge=0, le=10_000_000)] = None,
    max_price: Annotated[int | None, Query(ge=0, le=10_000_000)] = None,
    sort: Literal["newest", "price_asc", "price_desc", "popularity"] = "newest",
    featured: bool = False,
):
    if min_price is not None and max_price is not None and min_price > max_price:
        raise HTTPException(422, "Minimum price must be at most the maximum price.")
    conditions = [Variant.active.is_(True)]
    if min_price is not None:
        conditions.append(effective >= min_price)
    if max_price is not None:
        conditions.append(effective <= max_price)
    prices = (select(Variant.product_id, func.min(effective).label("price"))
              .where(*conditions).group_by(Variant.product_id).subquery())
    query = product_query().join(prices, prices.c.product_id == Product.id).where(Product.active.is_(True))
    if category:
        query = query.where(Product.category.has(Category.slug == category))
    if search.strip():
        pattern = f"%{escape_search(search.strip())}%"
        query = query.where(or_(Product.name.ilike(pattern, escape="\\"),
                                Product.description.ilike(pattern, escape="\\"),
                                Product.category.has(Category.name.ilike(pattern, escape="\\"))))
    if featured:
        query = query.where(Product.featured.is_(True))
    sort_column = {
        "newest": Product.created_at.desc(), "price_asc": prices.c.price.asc(),
        "price_desc": prices.c.price.desc(), "popularity": func.coalesce(sold.c.units, 0).desc(),
    }[sort]
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.execute(query.order_by(sort_column, Product.id.asc()).offset(offset(page, limit)).limit(limit))
    items = []
    for product, rating, reviews, units in rows:
        ids = {v.id for v in product.variants if (min_price is None or v.effective_price >= min_price)
               and (max_price is None or v.effective_price <= max_price)}
        items.append(product_view(product, rating, reviews, units, variant_ids=ids))
    return {"items": items, "total": total, "page": page, "limit": limit}


@router.get("/{slug}", response_model=ProductOut)
def product_detail(slug: str, db: DB):
    row = require(db.execute(product_query().where(Product.slug == slug, Product.active.is_(True))).one_or_none(),
                  "Product")
    return product_view(*row)

