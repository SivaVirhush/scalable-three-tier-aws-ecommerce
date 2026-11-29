from datetime import datetime, timedelta, timezone
from secrets import token_urlsafe
from typing import Annotated

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordBearer

from app.core.config import settings
from app.core.redis_client import RedisClient
from app.core.redis_sessions import RedisSessions, fingerprint
from app.db.models import AuthSession, User
from app.db.session import DB

passwords = PasswordHasher()
bearer = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/token", auto_error=False)
cookie_name = "retail_refresh"


def now():
    return datetime.now(timezone.utc)


def session_expiry():
    return now() + timedelta(seconds=settings().session_ttl_seconds)


def new_session(db, user, redis):
    if settings().session_backend == "redis":
        return RedisSessions(redis).create(user.id, user.session_version)
    token = token_urlsafe(48)
    record = AuthSession(user_id=user.id, token_hash=fingerprint(token), expires_at=session_expiry())
    db.add(record)
    db.flush()
    return record.id, token


def access_token(user, sid):
    return jwt.encode(
        {"sub": str(user.id), "sid": sid, "exp": now() + timedelta(minutes=15), "typ": "access"},
        settings().secret_key.get_secret_value(), algorithm="HS256",
    )


def verify_password(candidate, stored):
    try:
        return passwords.verify(stored, candidate)
    except VerificationError:
        return False


def invalid_session():
    return HTTPException(401, "Please sign in.", headers={"WWW-Authenticate": "Bearer"})


def check_origin(request: Request):
    origin = request.headers.get("origin")
    if origin and origin not in settings().cors_origins:
        raise HTTPException(403, "This origin is not allowed.")


def authenticated(db: DB, redis: RedisClient, token: Annotated[str | None, Depends(bearer)]):
    if not token:
        raise invalid_session()
    try:
        payload = jwt.decode(token, settings().secret_key.get_secret_value(), algorithms=["HS256"],
                             options={"require": ["sub", "sid", "exp", "typ"]})
        if payload["typ"] != "access":
            raise ValueError
        identifier = int(payload["sub"])
    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise invalid_session() from None
    sid = payload["sid"]
    if settings().session_backend == "redis":
        found = RedisSessions(redis).read(sid)
        if not found or found[0].user_id != identifier:
            raise invalid_session()
        return session_user(db, identifier, found[0].version)

    if type(sid) is not int:
        raise invalid_session()
    record = db.get(AuthSession, sid)
    if record is None or record.user_id != identifier or record.expires_at <= now():
        raise invalid_session()
    return session_user(db, identifier)


def session_user(db, identifier, version=None):
    user = db.get(User, identifier)
    if user is None or not user.active or (version is not None and version != user.session_version):
        raise invalid_session()
    return user


def as_customer(user: Annotated[User, Depends(authenticated)]):
    if user.role != "customer":
        raise HTTPException(403, "A customer account is required.")
    return user


def as_admin(user: Annotated[User, Depends(authenticated)]):
    if user.role != "admin":
        raise HTTPException(403, "An administrator account is required.")
    return user


Customer = Annotated[User, Depends(as_customer)]
Admin = Annotated[User, Depends(as_admin)]


