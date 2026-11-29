from fastapi import APIRouter
from pydantic import TypeAdapter, ValidationError
from redis.exceptions import RedisError
from sqlalchemy import select

from app.core.config import settings
from app.core.redis_client import RedisClient, dependency_unavailable, redis_key
from app.core.schemas import CategoryOut, delivery_url
from app.db.models import Category
from app.db.session import DB

router = APIRouter(prefix="/categories", tags=["Categories"])
category_payload = TypeAdapter(list[CategoryOut])


def category_view(record):
    return CategoryOut.model_validate(record)


def invalidate_category_cache(redis: RedisClient):
    if redis is not None and settings().category_cache_ttl_seconds:
        try:
            redis.delete(redis_key("cache:categories:v1"))
        except RedisError as error:
            dependency_unavailable("category_cache", error)


def public_categories(rows):
    for row in rows:
        row.image = delivery_url(row.image)
    return rows


@router.get("", response_model=list[CategoryOut])
def categories(db: DB, redis: RedisClient):
    ttl = settings().category_cache_ttl_seconds
    key = redis_key("cache:categories:v1")
    if redis is not None and ttl:
        try:
            cached = redis.get(key)
            if cached is not None:
                return public_categories(category_payload.validate_json(cached))
        except (RedisError, ValidationError) as error:
            dependency_unavailable("category_cache", error)

    rows = [category_view(row)
            for row in db.scalars(select(Category).order_by(Category.position, Category.id))]
    if redis is not None and ttl:
        try:
            redis.set(key, category_payload.dump_json(rows), ex=ttl)
        except RedisError as error:
            dependency_unavailable("category_cache", error)
    return public_categories(rows)
