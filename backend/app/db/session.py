from functools import lru_cache
from typing import Annotated

from fastapi import Depends
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.config import settings


@lru_cache
def engine():
    config = settings()
    return create_engine(
        config.database_url.get_secret_value(),
        pool_pre_ping=True,
        pool_size=config.db_pool_size,
        max_overflow=config.db_max_overflow,
        pool_timeout=config.db_pool_timeout_seconds,
        pool_recycle=config.db_pool_recycle_seconds,
        connect_args={"connect_timeout": config.db_connect_timeout_seconds},
        hide_parameters=True,
    )


def session():
    with Session(engine()) as db:
        yield db


DB = Annotated[Session, Depends(session)]
