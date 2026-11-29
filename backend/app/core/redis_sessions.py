import re
from hashlib import sha256
from secrets import compare_digest, token_urlsafe
from uuid import uuid4

from pydantic import BaseModel, Field, ValidationError
from redis import Redis
from redis.exceptions import RedisError

from app.core.config import settings
from app.core.redis_client import redis_key, session_unavailable

# Compare the complete record, including the old refresh digest, before rotating or deleting.
replace_session = """
if redis.call('GET', KEYS[1]) ~= ARGV[1] then
    return 0
end
if ARGV[2] == '' then
    return redis.call('DEL', KEYS[1])
end
redis.call('SET', KEYS[1], ARGV[2], 'EX', ARGV[3])
return 1
"""
session_id_pattern = re.compile(r"[a-f0-9]{32}")


def fingerprint(token: str) -> str:
    return sha256(token.encode()).hexdigest()


class RedisSession(BaseModel):
    user_id: int
    version: int
    token_hash: str = Field(pattern=r'^[a-f0-9]{64}$')


class RedisSessions:
    def __init__(self, client: Redis | None):
        if client is None:
            raise session_unavailable()
        self.client = client
        self.ttl = settings().session_ttl_seconds

    def create(self, user_id: int, version: int) -> tuple[str, str]:
        sid = uuid4().hex
        token = f"{sid}.{token_urlsafe(48)}"
        record = RedisSession(user_id=user_id, version=version, token_hash=fingerprint(token))
        try:
            stored = self.client.set(redis_key(f"session:v1:{sid}"), record.model_dump_json(), ex=self.ttl, nx=True)
        except RedisError as error:
            raise session_unavailable(error) from None
        if not stored:
            raise session_unavailable()
        return sid, token

    def read(self, sid: str) -> tuple[RedisSession, bytes] | None:
        if not isinstance(sid, str) or not session_id_pattern.fullmatch(sid):
            return None
        try:
            raw = self.client.get(redis_key(f"session:v1:{sid}"))
            if raw is not None:
                return RedisSession.model_validate_json(raw), raw
        except (RedisError, ValidationError) as error:
            raise session_unavailable(error) from None
        return None

    def read_refresh(self, token: str) -> tuple[str, RedisSession, bytes] | None:
        sid, separator, _ = token.partition(".")
        if separator and (found := self.read(sid)):
            record, raw = found
            if compare_digest(record.token_hash, fingerprint(token)):
                return sid, record, raw
        return None

    def rotate(self, sid: str, record: RedisSession, raw: bytes) -> str | None:
        token = f"{sid}.{token_urlsafe(48)}"
        record.token_hash = fingerprint(token)
        if self.replace(sid, raw, record.model_dump_json()):
            return token
        return None

    def replace(self, sid: str, raw: bytes, replacement: str = "") -> bool:
        try:
            return bool(self.client.eval(
                replace_session, 1, redis_key(f"session:v1:{sid}"), raw, replacement, self.ttl,
            ))
        except RedisError as error:
            raise session_unavailable(error) from None
