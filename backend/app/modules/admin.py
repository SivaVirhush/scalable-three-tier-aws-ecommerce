from datetime import date, datetime, time, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import Date, cast, func, select

from app.core.query import escape_search, paginated, require
from app.core.redis_client import RedisClient
from app.core.schemas import (
    CategoryIn, CategoryOut, Limit, Page, PageResult, ProductCreate, ProductIn,
    ProductOut, ReviewState, UserOut, VariantCreate, VariantIn, VariantOut,
)
from app.core.config import settings
from app.core.security import Admin, now
from app.db.models import (
    AuthSession, Category, Coupon, Order, Payment, Product, ProductImage, Review, User, Variant,
)
from app.db.session import DB
from app.modules.categories import category_view, invalidate_category_cache
from app.modules.coupons import CouponIn, CouponOut
from app.modules.inventory import lock_variants, move
from app.modules.orders import OrderSummary, summary_query
from app.modules.products import product_view
from app.modules.reviews import Moderate, ReviewOut, review_view

router = APIRouter(prefix="/admin", tags=["Administration"])


def apply(record, data):
    for field, value in data.items():
        setattr(record, field, value)


def lock_product(db, product_id):
    return require(db.scalar(select(Product).where(Product.id == product_id).with_for_update(of=Product)), "Product")


def set_product(db, product, data):
    require(db.get(Category, data.category_id), "Category")
    apply(product, data.model_dump(exclude={"images", "variants"}))
    product.images = [ProductImage(**asset.model_dump()) for asset in data.images]


def add_variant(db, product, data, actor_id):
    variant = Variant(product_id=product.id, **data.model_dump(exclude={"stock"}))
    db.add(variant)
    db.flush()
    if data.stock:
        move(db, variant, data.stock, "Initial stock", actor_id)
    return variant


@router.get("/products", response_model=PageResult[ProductOut])
def products(db: DB, user: Admin, page: Page = 1, limit: Limit = 25,
             search: Annotated[str, Query(max_length=120)] = ""):
    query = select(Product).order_by(Product.id.desc())
    if search.strip():
        query = query.where(Product.name.ilike(f"%{escape_search(search.strip())}%", escape="\\"))
    return paginated(db, query, page, limit, lambda p: product_view(p, public=False))


@router.get("/products/{product_id}", response_model=ProductOut)
def product(product_id: int, db: DB, user: Admin):
    return product_view(require(db.get(Product, product_id), "Product"), public=False)


@router.post("/products", response_model=ProductOut, status_code=201)
def create_product(data: ProductCreate, db: DB, user: Admin):
    row = Product()
    set_product(db, row, data)
    if data.active and not any(variant.active for variant in data.variants):
        raise HTTPException(422, "An active product needs an active variant.")
    db.add(row)
    db.flush()
    for variant in data.variants:
        add_variant(db, row, variant, user.id)
    db.commit()
    return product_view(row, public=False)


@router.patch("/products/{product_id}", response_model=ProductOut)
def update_product(product_id: int, data: ProductIn, db: DB, user: Admin):
    row = lock_product(db, product_id)
    lock_variants(db, [v.id for v in row.variants])
    if data.active and not any(v.active for v in row.variants):
        raise HTTPException(422, "An active product needs an active variant.")
    set_product(db, row, data)
    db.commit()
    return product_view(row, public=False)


@router.delete("/products/{product_id}", status_code=204)
def archive_product(product_id: int, db: DB, user: Admin):
    row = lock_product(db, product_id)
    lock_variants(db, [v.id for v in row.variants])
    row.active = False
    db.commit()


@router.post("/products/{product_id}/variants", response_model=VariantOut, status_code=201)
def create_variant(product_id: int, data: VariantCreate, db: DB, user: Admin):
    row = add_variant(db, lock_product(db, product_id), data, user.id)
    db.commit()
    return row


@router.patch("/products/{product_id}/variants/{variant_id}", response_model=VariantOut)
def update_variant(product_id: int, variant_id: int, data: VariantIn, db: DB, user: Admin):
    product = lock_product(db, product_id)
    row = lock_variants(db, [variant_id]).get(variant_id)
    row = require(row if row and row.product_id == product_id else None, "Variant")
    if product.active and not data.active and not any(v.id != row.id and v.active for v in product.variants):
        raise HTTPException(409, "Archive the product before disabling its last active variant.")
    apply(row, data.model_dump())
    db.commit()
    return row


@router.get("/categories", response_model=list[CategoryOut])
def categories(db: DB, user: Admin):
    return [category_view(row)
            for row in db.scalars(select(Category).order_by(Category.position, Category.id))]


@router.get("/categories/{category_id}", response_model=CategoryOut)
def category(category_id: int, db: DB, user: Admin):
    return category_view(require(db.get(Category, category_id), "Category"))


@router.patch("/categories/{category_id}", response_model=CategoryOut)
def update_category(category_id: int, data: CategoryIn, db: DB, user: Admin, redis: RedisClient):
    row = require(db.get(Category, category_id), "Category")
    apply(row, data.model_dump())
    db.commit()
    invalidate_category_cache(redis)
    return category_view(row)


class CustomerUpdate(BaseModel):
    active: bool


class CustomerDetail(UserOut):
    orders: PageResult[OrderSummary]


def get_customer(db, customer_id, lock=False):
    query = select(User).where(User.id == customer_id, User.role == "customer")
    return require(db.scalar(query.with_for_update() if lock else query), "Customer")


@router.get("/customers", response_model=PageResult[UserOut])
def customers(db: DB, user: Admin, page: Page = 1, limit: Limit = 25,
              search: Annotated[str, Query(max_length=120)] = ""):
    query = select(User).where(User.role == "customer").order_by(User.id.desc())
    if search.strip():
        value = f"%{escape_search(search.strip())}%"
        query = query.where(User.name.ilike(value, escape="\\") | User.email.ilike(value, escape="\\"))
    return paginated(db, query, page, limit)


@router.get("/customers/{customer_id}", response_model=CustomerDetail)
def customer(customer_id: int, db: DB, user: Admin, page: Page = 1, limit: Limit = 25):
    row = get_customer(db, customer_id)
    query = summary_query().where(Order.user_id == customer_id).order_by(Order.id.desc())
    return CustomerDetail(**UserOut.model_validate(row).model_dump(), orders=paginated(db, query, page, limit))


@router.patch("/customers/{customer_id}", response_model=UserOut)
def update_customer(customer_id: int, data: CustomerUpdate, db: DB, user: Admin):
    row = get_customer(db, customer_id, lock=True)
    row.active = data.active
    if not row.active:
        row.session_version += 1
        for record in db.scalars(select(AuthSession).where(AuthSession.user_id == row.id)):
            db.delete(record)
    db.commit()
    return row


@router.get("/coupons", response_model=PageResult[CouponOut])
def coupons(db: DB, user: Admin, page: Page = 1, limit: Limit = 25):
    return paginated(db, select(Coupon).order_by(Coupon.id.desc()), page, limit)


@router.get("/coupons/{coupon_id}", response_model=CouponOut)
def coupon(coupon_id: int, db: DB, user: Admin):
    return require(db.get(Coupon, coupon_id), "Coupon")


@router.post("/coupons", response_model=CouponOut, status_code=201)
def create_coupon(data: CouponIn, db: DB, user: Admin):
    row = Coupon(**data.model_dump())
    db.add(row)
    db.commit()
    return row


def lock_coupon(db, coupon_id):
    return require(db.scalar(select(Coupon).where(Coupon.id == coupon_id).with_for_update()), "Coupon")


@router.patch("/coupons/{coupon_id}", response_model=CouponOut)
def update_coupon(coupon_id: int, data: CouponIn, db: DB, user: Admin):
    row = lock_coupon(db, coupon_id)
    apply(row, data.model_dump())
    db.commit()
    return row


@router.delete("/coupons/{coupon_id}", status_code=204)
def archive_coupon(coupon_id: int, db: DB, user: Admin):
    lock_coupon(db, coupon_id).active = False
    db.commit()


@router.get("/reviews", response_model=PageResult[ReviewOut])
def reviews(db: DB, user: Admin, page: Page = 1, limit: Limit = 25, status: ReviewState | None = None):
    query = select(Review).order_by(Review.id.desc())
    if status:
        query = query.where(Review.status == status)
    return paginated(db, query, page, limit, review_view)


@router.patch("/reviews/{review_id}/moderation", response_model=ReviewOut)
def moderate(review_id: int, data: Moderate, db: DB, user: Admin):
    row = require(db.get(Review, review_id), "Review")
    row.status = data.status
    db.commit()
    return review_view(row)


class DashboardOut(BaseModel):
    active_products: int
    active_customers: int
    open_orders: int
    low_stock_variants: int
    pending_reviews: int
    recent_orders: list[OrderSummary]


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(db: DB, user: Admin):
    def count(model, *conditions):
        return db.scalar(select(func.count()).select_from(model).where(*conditions))

    return DashboardOut(
        active_products=count(Product, Product.active.is_(True)),
        active_customers=count(User, User.role == "customer", User.active.is_(True)),
        open_orders=count(Order, Order.status.in_(("confirmed", "processing", "shipped"))),
        low_stock_variants=count(Variant, Variant.active.is_(True), Variant.stock <= 5,
                                 Variant.product.has(Product.active.is_(True))),
        pending_reviews=count(Review, Review.status == "pending"),
        recent_orders=list(db.scalars(summary_query().order_by(Order.id.desc()).limit(6))),
    )


class SalesDay(BaseModel):
    day: date
    orders: int
    order_total: int
    collected_total: int


class SalesOut(BaseModel):
    currency: str
    start: date
    end: date
    orders: int
    order_total: int
    collected_total: int
    days: list[SalesDay]


@router.get("/sales", response_model=SalesOut)
def sales(db: DB, user: Admin, start: date | None = None, end: date | None = None):
    end = end or now().date()
    start = start or end - timedelta(days=29)
    days = (end - start).days + 1
    if not 1 <= days <= 366 or end == date.max:
        raise HTTPException(422, "Choose a date range between one and 366 days.")
    lower = datetime.combine(start, time.min, timezone.utc)
    upper = datetime.combine(end + timedelta(days=1), time.min, timezone.utc)
    currency = settings().store_currency
    placed_day = cast(func.timezone("UTC", Order.created_at), Date)
    paid_day = cast(func.timezone("UTC", Payment.paid_at), Date)
    order_counts = {key: (quantity, total) for key, quantity, total in db.execute(
        select(placed_day, func.count(), func.sum(Order.total)).where(
            Order.status != "cancelled", Order.created_at >= lower, Order.created_at < upper,
            Order.currency == currency,
        ).group_by(placed_day)
    )}
    collected = dict(db.execute(
        select(paid_day, func.sum(Payment.amount)).where(
            Payment.status == "paid", Payment.paid_at >= lower, Payment.paid_at < upper,
            Payment.currency == currency,
        ).group_by(paid_day)
    ).all())
    series = []
    for index in range(days):
        day = start + timedelta(days=index)
        number, total = order_counts.get(day, (0, 0))
        series.append(SalesDay(day=day, orders=number, order_total=total, collected_total=collected.get(day, 0)))
    return SalesOut(currency=currency, start=start, end=end, days=series,
                    orders=sum(day.orders for day in series),
                    order_total=sum(day.order_total for day in series),
                    collected_total=sum(day.collected_total for day in series))

