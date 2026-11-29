from datetime import datetime
from pydantic import BaseModel, Field
from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app.core.query import paginated, require
from app.core.schemas import Limit, ORM, Page, PageResult, ReviewState
from app.core.security import Customer
from app.db.models import Review
from app.db.session import DB
from app.modules.products import by_slug

router = APIRouter(tags=["Reviews"])


class ReviewIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    body: str = Field(min_length=5, max_length=3000)

    def cleaned_text(self):
        value = self.body.strip()
        if len(value) < 5:
            raise HTTPException(422, "Enter at least five characters for the review.")
        return value


class ReviewOut(ORM):
    id: int
    product_id: int
    rating: int
    body: str
    status: ReviewState
    author: str
    created_at: datetime
    updated_at: datetime


class Moderate(BaseModel):
    status: ReviewState


def review_view(row):
    return ReviewOut(id=row.id, product_id=row.product_id, rating=row.rating, body=row.body,
                     status=row.status, author=row.user.name, created_at=row.created_at, updated_at=row.updated_at)


@router.get("/products/{slug}/reviews", response_model=PageResult[ReviewOut])
def reviews(slug: str, db: DB, page: Page = 1, limit: Limit = 10):
    product = by_slug(db, slug)
    query = select(Review).where(Review.product_id == product.id, Review.status == "published").order_by(Review.id.desc())
    return paginated(db, query, page, limit, review_view)


@router.get("/products/{slug}/reviews/me", response_model=ReviewOut | None)
def my_review(slug: str, db: DB, user: Customer):
    product = by_slug(db, slug)
    row = db.scalar(select(Review).where(Review.product_id == product.id, Review.user_id == user.id))
    return review_view(row) if row else None


@router.post("/products/{slug}/reviews", response_model=ReviewOut, status_code=201)
def create_review(slug: str, data: ReviewIn, db: DB, user: Customer):
    product = by_slug(db, slug)
    if db.scalar(select(Review.id).where(Review.product_id == product.id, Review.user_id == user.id)):
        raise HTTPException(409, "You already reviewed this product.")
    row = Review(user_id=user.id, product_id=product.id, rating=data.rating, body=data.cleaned_text())
    db.add(row)
    db.commit()
    return review_view(row)


def own_review(db, review_id, user_id):
    return require(db.scalar(select(Review).where(Review.id == review_id, Review.user_id == user_id)), "Review")


@router.patch("/reviews/{review_id}", response_model=ReviewOut)
def update_review(review_id: int, data: ReviewIn, db: DB, user: Customer):
    row = own_review(db, review_id, user.id)
    row.rating = data.rating
    row.body = data.cleaned_text()
    row.status = "pending"
    db.commit()
    return review_view(row)


@router.delete("/reviews/{review_id}", status_code=204)
def delete_review(review_id: int, db: DB, user: Customer):
    db.delete(own_review(db, review_id, user.id))
    db.commit()

