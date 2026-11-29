"""Run with SESSION_BACKEND=redis against a dedicated PostgreSQL and Redis test setup."""

from concurrent.futures import ThreadPoolExecutor
from secrets import token_urlsafe
from threading import Barrier
from time import monotonic, sleep
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from redis.exceptions import ConnectionError

from app import main
from app.core.config import settings
from app.core.redis_client import create_redis, redis_key
from app.core.redis_sessions import RedisSessions

pytestmark = pytest.mark.skipif(settings().session_backend != "redis", reason="Run in Redis session mode")
api = "/api/v1"


@pytest.fixture
def redis():
    with create_redis(settings()) as client:
        yield client


def register(client):
    response = client.post(f"{api}/auth/register", json={
        "email": f"redis-{uuid4().hex}@example.com", "name": "Redis Shopper", "password": token_urlsafe(24),
    })
    assert response.status_code == 201, response.text
    client.headers["Authorization"] = f"Bearer {response.json()['access_token']}"
    return client.cookies["retail_refresh"]


def test_cross_client_session_refresh_and_logout():
    with TestClient(main.app) as first, TestClient(main.app) as second:
        original = register(first)
        second.headers["Authorization"] = first.headers["Authorization"]
        assert second.get(f"{api}/users/me").status_code == 200
        refreshed = second.post(f"{api}/auth/refresh", headers={"Cookie": f"retail_refresh={original}"})
        assert refreshed.status_code == 200
        assert second.cookies["retail_refresh"] != original
        assert first.post(f"{api}/auth/refresh").status_code == 401
        assert second.post(f"{api}/auth/logout").status_code == 204
        assert first.get(f"{api}/users/me").status_code == 401


def test_session_ttl_and_atomic_rotation(redis, monkeypatch):
    monkeypatch.setattr(settings(), "session_ttl_seconds", 60)
    sessions = RedisSessions(redis)
    sid, token = sessions.create(1, 0)
    key = redis_key(f"session:v1:{sid}")
    assert 55 <= redis.ttl(key) <= 60
    redis.expire(key, 30)
    assert token.encode() not in redis.get(key)

    barrier = Barrier(2, timeout=10)

    def rotate():
        with create_redis(settings()) as other:
            worker = RedisSessions(other)
            found_sid, record, raw = worker.read_refresh(token)
            barrier.wait()
            return worker.rotate(found_sid, record, raw)

    try:
        with ThreadPoolExecutor(max_workers=2) as workers:
            first, second = workers.map(lambda _: rotate(), range(2))
        assert (first is None) != (second is None)
        assert sessions.read_refresh(token) is None
        assert sessions.read_refresh(first or second) is not None
        assert 55 <= redis.ttl(key) <= 60
        redis.pexpire(key, 10)
        deadline = monotonic() + 2
        while redis.exists(key) and monotonic() < deadline:
            sleep(0.1)
        assert sessions.read(sid) is None
    finally:
        redis.delete(key)


def test_category_cache_miss_and_hit(redis):
    key = redis_key("cache:categories:v1")
    redis.delete(key)
    try:
        with TestClient(main.app) as client:
            initial = client.get(f"{api}/categories")
            assert initial.status_code == 200 and len(initial.json()) == 4
            assert initial.headers["Cache-Control"] == "no-store"
            assert 0 < redis.ttl(key) <= settings().category_cache_ttl_seconds
            redis.set(key, "[]", ex=10)
            assert client.get(f"{api}/categories").json() == []
    finally:
        redis.delete(key)


def test_redis_outage_keeps_public_reads_and_fails_closed(monkeypatch):
    class UnavailableRedis:
        def get(self, *args):
            raise ConnectionError("fixture details")

        def set(self, *args, **kwargs):
            raise ConnectionError("fixture details")

        def ping(self):
            raise ConnectionError("fixture details")

        def close(self):
            pass

    with TestClient(main.app) as healthy:
        register(healthy)
        assert healthy.get("/health").status_code == 200
        monkeypatch.setattr(main, "create_redis", lambda _: UnavailableRedis())
        with TestClient(main.app) as degraded:
            degraded.headers["Authorization"] = healthy.headers["Authorization"]
            degraded.cookies.set("retail_refresh", healthy.cookies["retail_refresh"], path=f"{api}/auth")
            assert degraded.get("/health/live").status_code == 200
            assert degraded.get("/health").json() == {"status": "unavailable"}
            assert degraded.get("/health").status_code == 503
            response = degraded.get(f"{api}/users/me", headers={"Origin": settings().cors_origins[0]})
            assert response.status_code == 503 and "fixture details" not in response.text
            assert response.headers["Access-Control-Allow-Origin"] == settings().cors_origins[0]
            assert response.headers["X-Request-ID"]
            assert degraded.post(f"{api}/auth/refresh").status_code == 503
            assert degraded.post(f"{api}/auth/logout").status_code == 503
            assert len(degraded.get(f"{api}/categories").json()) == 4
