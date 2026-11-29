import json
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from time import perf_counter
from uuid import uuid4

from fastapi import APIRouter, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from starlette.exceptions import HTTPException

from app.core.config import settings
from app.core.redis_client import RedisClient, create_redis, dependency_unavailable
from app.db.session import engine
from app.modules import admin, auth, cart, categories, coupons, inventory, orders, payments, products, reviews, users, wishlist

configuration = settings()
logger = logging.getLogger("retail")


class JsonFormatter(logging.Formatter):
    def format(self, record):
        fields = {
            "timestamp": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "event": record.getMessage(),
        }
        for name in ("request_id", "method", "route", "status", "duration_ms", "dependency", "error_type"):
            if hasattr(record, name):
                fields[name] = getattr(record, name)
        return json.dumps(fields)


handler = logging.StreamHandler()
handler.setFormatter(JsonFormatter() if configuration.log_format == "json" else logging.Formatter(
    "%(levelname)s %(name)s %(message)s request=%(request_id)s method=%(method)s route=%(route)s "
    "status=%(status)s duration_ms=%(duration_ms)s dependency=%(dependency)s error_type=%(error_type)s",
    defaults=dict.fromkeys(("request_id", "method", "route", "status", "duration_ms", "dependency", "error_type"), "-"),
))
logger.addHandler(handler)
logger.setLevel(configuration.log_level)
logger.propagate = False


@asynccontextmanager
async def lifespan(app: FastAPI):
    redis = create_redis(configuration)
    database = engine()
    try:
        yield {"redis": redis}
    finally:
        try:
            if redis is not None:
                redis.close()
        finally:
            database.dispose()


app = FastAPI(title="Form & Field API", version="1.0.0", lifespan=lifespan)
api = APIRouter(prefix="/api/v1")
for module in (auth, users, categories, products, cart, wishlist, orders, payments, inventory, reviews, coupons, admin):
    api.include_router(module.router)
api.include_router(coupons.store_router)
app.include_router(api)


@app.middleware("http")
async def track_request(request: Request, call_next):
    identifier = uuid4().hex
    started = perf_counter()
    error_type = None
    try:
        response = await call_next(request)
    except Exception as error:
        error_type = type(error).__name__
        response = JSONResponse({"detail": "An unexpected error occurred."}, status_code=500)
    response.headers["X-Request-ID"] = identifier
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    route = request.scope.get("route")
    logger.log(logging.ERROR if error_type else logging.INFO, "http_request", extra={
        "request_id": identifier,
        "method": request.method,
        "route": getattr(route, "path", "unmatched"),
        "status": response.status_code,
        "duration_ms": round((perf_counter() - started) * 1000, 1),
        "error_type": error_type,
    })
    return response


@app.exception_handler(HTTPException)
async def http_error(request: Request, exc: HTTPException):
    return JSONResponse({"detail": exc.detail}, status_code=exc.status_code, headers=exc.headers)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    return JSONResponse({"detail": "Check the fields and try again.", "errors": [
        {"field": ".".join(str(part) for part in error["loc"]), "message": error["msg"]}
        for error in exc.errors()
    ]}, status_code=422)


@app.exception_handler(IntegrityError)
async def integrity_error(request: Request, exc: IntegrityError):
    return JSONResponse({"detail": "This value is already in use or conflicts with an existing record."},
                        status_code=409)


@app.get("/health/live", tags=["Health"])
def live():
    return JSONResponse({"status": "ok"}, headers={"Cache-Control": "no-store"})


@app.get("/health", tags=["Health"])
def health(redis: RedisClient):
    try:
        with engine().connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError as error:
        dependency_unavailable("postgres", error)
        return JSONResponse({"status": "unavailable"}, 503, headers={"Cache-Control": "no-store"})
    if settings().session_backend == "redis":
        try:
            if redis is None or not redis.ping():
                raise RedisError
        except RedisError as error:
            dependency_unavailable("redis_sessions", error)
            return JSONResponse({"status": "unavailable"}, 503, headers={"Cache-Control": "no-store"})
    return live()


# Keep CORS outside the request middleware so allowed origins can read error responses.
app.add_middleware(
    CORSMiddleware, allow_origins=configuration.cors_origins, allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key"], expose_headers=["X-Request-ID"],
)
