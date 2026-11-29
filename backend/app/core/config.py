from functools import lru_cache
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    app_env: Literal["local", "production"] = "local"
    database_url: SecretStr
    db_pool_size: int = Field(default=3, ge=1)
    db_max_overflow: int = Field(default=2, ge=0)
    db_pool_timeout_seconds: float = Field(default=5, gt=0)
    db_connect_timeout_seconds: int = Field(default=5, ge=2)
    db_pool_recycle_seconds: int = Field(default=900, ge=1)

    session_backend: Literal["postgres", "redis"] = "postgres"
    session_ttl_seconds: int = Field(default=14 * 24 * 60 * 60, ge=1)
    redis_url: SecretStr | None = None
    redis_key_prefix: str = Field(default="form-field:local", pattern=r"^[a-zA-Z0-9:_-]+$")
    redis_connect_timeout_seconds: float = Field(default=1, gt=0)
    redis_socket_timeout_seconds: float = Field(default=1, gt=0)
    redis_max_connections: int = Field(default=16, ge=1)
    redis_ca_cert: str | None = None
    category_cache_ttl_seconds: int = Field(default=60, ge=0)

    secret_key: SecretStr = Field(min_length=32)
    cors_origins: list[str] = ["http://localhost:5173"]
    store_currency: str = Field(default="USD", pattern=r"^[A-Z]{3}$")
    cookie_secure: bool = False
    image_base_url: str = ""
    free_shipping_minimum: int = Field(default=10000, ge=0, le=10_000_000)
    shipping_fee: int = Field(default=800, ge=0, le=10_000_000)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_format: Literal["text", "json"] = "text"

    @field_validator("cors_origins")
    @classmethod
    def validate_origins(cls, origins):
        for origin in origins:
            url = urlsplit(origin)
            if (
                url.scheme not in {"http", "https"} or not url.hostname or url.username is not None
                or url.path or url.query or url.fragment or "*" in origin or url.port == 0
                or origin != f"{url.scheme}://{url.netloc}" or any(char.isspace() for char in origin)
            ):
                raise ValueError("CORS_ORIGINS must contain explicit HTTP(S) origins without paths.")
        return origins

    @model_validator(mode="after")
    def validate_deployment(self):
        redis_url = self.redis_url.get_secret_value() if self.redis_url else ""
        if redis_url:
            try:
                url = urlsplit(redis_url)
                if (
                    url.scheme not in {"redis", "rediss"} or not url.hostname or url.port == 0
                    or "?" in redis_url or "#" in redis_url
                ):
                    raise ValueError
            except ValueError:
                raise ValueError("Use a redis:// or rediss:// URL without query parameters.") from None
        if self.session_backend == "redis" and not redis_url:
            raise ValueError("REDIS_URL is required for Redis sessions.")
        if self.app_env == "production":
            if not self.cookie_secure or self.session_backend != "redis" or not redis_url.startswith("rediss://"):
                raise ValueError("Production requires secure cookies and Redis sessions over TLS.")
            if not self.cors_origins or not all(origin.startswith("https://") for origin in self.cors_origins):
                raise ValueError("Set the allowed HTTPS frontend origins for production.")
            try:
                query = make_url(self.database_url.get_secret_value()).query
            except (ArgumentError, ValueError, TypeError):
                raise ValueError("Set a valid PostgreSQL DATABASE_URL.") from None
            if query.get("sslmode") != "verify-full" or not query.get("sslrootcert"):
                raise ValueError("Production DATABASE_URL requires sslmode=verify-full and sslrootcert.")
        return self


@lru_cache
def settings() -> Settings:
    return Settings()
