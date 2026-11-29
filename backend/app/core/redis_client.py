import logging
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from redis import Redis
from redis.backoff import NoBackoff
from redis.retry import Retry

from app.core.config import Settings, settings

logger = logging.getLogger("retail.redis")


def create_redis(config: Settings) -> Redis | None:
    if not config.redis_url:
        return None
    url = config.redis_url.get_secret_value()
    tls = {}
    if url.startswith("rediss://"):
        tls = {"ssl_cert_reqs": "required", "ssl_check_hostname": True, "ssl_ca_certs": config.redis_ca_cert}
    return Redis.from_url(
        url,
        socket_connect_timeout=config.redis_connect_timeout_seconds,
        socket_timeout=config.redis_socket_timeout_seconds,
        max_connections=config.redis_max_connections,
        retry=Retry(NoBackoff(), 0),
        health_check_interval=30,
        **tls,
    )


def redis_client(request: Request) -> Redis | None:
    return getattr(request.state, "redis", None)


RedisClient = Annotated[Redis | None, Depends(redis_client)]


def redis_key(name: str) -> str:
    return f"{settings().redis_key_prefix}:{name}"


def dependency_unavailable(dependency: str, error: Exception | None = None):
    logger.warning("dependency_unavailable", extra={
        "dependency": dependency,
        "error_type": type(error).__name__ if error else None,
    })


def session_unavailable(error: Exception | None = None) -> HTTPException:
    dependency_unavailable("redis_sessions", error)
    return HTTPException(503, "Sign-in is temporarily unavailable. Please try again.")
