from fastapi import HTTPException
from sqlalchemy import func, select


def require(record, label):
    if record is None:
        raise HTTPException(404, f"{label} was not found.")
    return record


def offset(page, limit):
    return (page - 1) * limit


def paginated(db, query, page, limit, serialize=lambda record: record):
    count = db.scalar(select(func.count()).select_from(query.order_by(None).subquery()))
    records = db.scalars(query.offset(offset(page, limit)).limit(limit)).all()
    return {"items": [serialize(record) for record in records], "total": count, "page": page, "limit": limit}


def escape_search(value):
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")

