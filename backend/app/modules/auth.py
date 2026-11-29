import secrets

from fastapi import APIRouter, Form, HTTPException, Request, Response
from pydantic import ValidationError
from sqlalchemy import select

from app.core.config import settings
from app.core.redis_client import RedisClient
from app.core.redis_sessions import RedisSessions, fingerprint
from app.core.schemas import Login, Register, SessionOut
from app.core.security import (
    access_token, check_origin, cookie_name, invalid_session, new_session, now, passwords,
    session_expiry, session_user, token_urlsafe, verify_password,
)
from app.db.models import AuthSession, Cart, User
from app.db.session import DB

router = APIRouter(prefix="/auth", tags=["Authentication"])
dummy_password_hash = passwords.hash(secrets.token_urlsafe(32))


def send_session(response, user, sid, refresh):
    response.set_cookie(cookie_name, refresh, max_age=settings().session_ttl_seconds,
                        httponly=True, secure=settings().cookie_secure, samesite="lax",
                        path="/api/v1/auth")
    return SessionOut(access_token=access_token(user, sid), user=user)


@router.post("/register", response_model=SessionOut, status_code=201)
def register(data: Register, db: DB, redis: RedisClient, request: Request, response: Response):
    check_origin(request)
    email = data.email.lower()
    if db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(409, "An account already uses this email.")
    user = User(email=email, name=data.name, password_hash=passwords.hash(data.password))
    db.add(user)
    db.flush()
    db.add(Cart(user_id=user.id))
    sid, refresh = new_session(db, user, redis)
    result = send_session(response, user, sid, refresh)
    db.commit()
    return result


def login_with_password(data, db, redis, request, response):
    check_origin(request)
    user = db.scalar(select(User).where(User.email == data.email.lower()))
    valid = verify_password(data.password, user.password_hash if user else dummy_password_hash)
    if not valid or not user or not user.active:
        raise HTTPException(401, "Email or password is incorrect.")
    if passwords.check_needs_rehash(user.password_hash):
        user.password_hash = passwords.hash(data.password)
    sid, refresh = new_session(db, user, redis)
    result = send_session(response, user, sid, refresh)
    db.commit()
    return result


@router.post("/login", response_model=SessionOut)
def login(data: Login, db: DB, redis: RedisClient, request: Request, response: Response):
    return login_with_password(data, db, redis, request, response)


@router.post("/token", response_model=SessionOut)
def swagger_token(db: DB, redis: RedisClient, request: Request, response: Response,
                  username: str = Form(max_length=254), password: str = Form(max_length=128)):
    try:
        data = Login(email=username, password=password)
    except ValidationError:
        raise HTTPException(422, "Enter an email address and a valid password.") from None
    return login_with_password(data, db, redis, request, response)


def lock_session(db, token):
    return db.scalar(select(AuthSession).where(AuthSession.token_hash == fingerprint(token)).with_for_update())


@router.post("/refresh", response_model=SessionOut)
def refresh_session(db: DB, redis: RedisClient, request: Request, response: Response):
    check_origin(request)
    token = request.cookies.get(cookie_name)
    if not token or len(token) > 120:
        raise invalid_session()
    if settings().session_backend == "redis":
        sessions = RedisSessions(redis)
        found = sessions.read_refresh(token)
        if not found:
            raise invalid_session()
        sid, record, raw = found
        user = session_user(db, record.user_id, record.version)
        replacement = sessions.rotate(sid, record, raw)
        if not replacement:
            raise invalid_session()
        return send_session(response, user, sid, replacement)

    record = lock_session(db, token)
    if not record or record.expires_at <= now():
        raise invalid_session()
    user = session_user(db, record.user_id)
    replacement = token_urlsafe(48)
    record.token_hash = fingerprint(replacement)
    record.expires_at = session_expiry()
    result = send_session(response, user, record.id, replacement)
    db.commit()
    return result


@router.post("/logout", status_code=204)
def logout(db: DB, redis: RedisClient, request: Request, response: Response):
    check_origin(request)
    token = request.cookies.get(cookie_name)
    if token and len(token) <= 120:
        if settings().session_backend == "redis":
            sessions = RedisSessions(redis)
            if found := sessions.read_refresh(token):
                sid, _, raw = found
                sessions.replace(sid, raw)
        elif record := lock_session(db, token):
            db.delete(record)
            db.commit()
    response.delete_cookie(cookie_name, path="/api/v1/auth", httponly=True,
                           secure=settings().cookie_secure, samesite="lax")
