"""Typed application settings loaded from environment variables (prefix DEVTOOLS_)."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _split(value: str) -> list[str]:
    return [item.strip() for item in value.replace(" ", ",").split(",") if item.strip()]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="DEVTOOLS_", env_file=".env", extra="ignore")

    # --- core ---
    log_level: str = "INFO"
    transport: Literal["stdio", "streamable-http"] = "stdio"
    host: str = "127.0.0.1"
    port: int = 8000
    http_timeout_seconds: float = 10.0
    stateless_http: bool = True  # stateless => horizontally scalable (Cloud Run, ECS, k8s)

    # --- GitHub ---
    github_token: SecretStr | None = None
    github_api_url: str = "https://api.github.com"

    # --- authentication (HTTP transport) ---
    jwt_secret: SecretStr | None = None  # HS256 shared secret (>= 32 chars)
    jwt_jwks_url: str | None = None  # for RS256/ES256 via an external IdP
    jwt_issuer: str | None = None
    jwt_audience: str | None = None
    jwt_algorithms: str = "HS256"
    local_scopes: str = "repo:read,code:search,code:read,deps:read,docs:read"  # stdio principal

    # --- rate limiting / proxy ---
    rate_limit_per_minute: int = 120
    rate_limit_burst: int = 30
    auth_fail_per_minute: int = 20
    trusted_proxy_hops: int = 0  # 1 on Cloud Run: use the right-most X-Forwarded-For entry

    # --- optional capabilities: a tool group is only registered when configured ---
    workspace_root: Path | None = None
    docs_dir: Path | None = None
    embedder: Literal["hashing", "fastembed"] = "hashing"  # fastembed needs [embeddings] extra
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    database_path: Path | None = None
    db_max_rows: int = 200
    db_timeout_seconds: float = 3.0
    enable_test_runner: bool = False
    test_image: str = "python:3.12-slim"
    test_timeout_seconds: int = 60
    osv_api_url: str = "https://api.osv.dev"

    @field_validator("jwt_secret")
    @classmethod
    def _secret_strength(cls, v: SecretStr | None) -> SecretStr | None:
        if v is not None and len(v.get_secret_value()) < 32:
            raise ValueError("DEVTOOLS_JWT_SECRET must be at least 32 characters")
        return v

    @property
    def local_scope_set(self) -> frozenset[str]:
        return frozenset(_split(self.local_scopes))

    @property
    def algorithm_list(self) -> list[str]:
        algs = _split(self.jwt_algorithms)
        if any(a.lower() == "none" for a in algs):
            raise ValueError("The 'none' JWT algorithm is not allowed")
        return algs


@lru_cache
def get_settings() -> Settings:
    return Settings()
