"""
backend/app/config.py
---------------------
集中管理应用配置，通过环境变量注入，兼容 SQLite（开发）与 PostgreSQL（生产）。
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # ---- 运行环境 ------------------------------------------------------
    APP_ENV: Literal["development", "test", "production"] = "development"

    # ---- 数据库 --------------------------------------------------------
    DATABASE_URL: str = "sqlite:///./ancient_calculus.db"
    # 若使用 PostgreSQL，通过环境变量覆盖：
    # DATABASE_URL=postgresql+psycopg2://user:password@host:5432/eaam

    # ---- 应用基础信息 -------------------------------------------------
    APP_TITLE:       str = "EAAM API"
    APP_DESCRIPTION: str = "East Asian Ancient Microbiome Database"
    APP_VERSION:     str = "1.0.0"

    # ---- CORS ---------------------------------------------------------
    CORS_ORIGINS: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:3000",
            "http://localhost:9039",
        ]
    )
    CORS_ALLOW_CREDENTIALS: bool = True

    # ---- Admin --------------------------------------------------------
    ADMIN_USERNAME: str = "admin"
    ADMIN_PASSWORD: str = "change-me"
    ADMIN_TOKEN_TTL_HOURS: int = Field(default=12, ge=1, le=168)
    ADMIN_UPLOAD_DIR: str = "./uploads"
    ADMIN_LOGIN_MAX_ATTEMPTS: int = Field(default=5, ge=1, le=100)
    ADMIN_LOGIN_WINDOW_SECONDS: int = Field(default=300, ge=1, le=86_400)

    @field_validator("CORS_ORIGINS")
    @classmethod
    def normalize_cors_origins(cls, origins: list[str]) -> list[str]:
        """Normalize configured origins and remove duplicates."""
        normalized: list[str] = []
        for origin in origins:
            value = origin.strip().rstrip("/")
            if value and value not in normalized:
                normalized.append(value)
        return normalized

    @model_validator(mode="after")
    def reject_unsafe_settings(self) -> "Settings":
        """Fail closed when a production deployment uses unsafe defaults."""
        if self.CORS_ALLOW_CREDENTIALS and "*" in self.CORS_ORIGINS:
            raise ValueError(
                "CORS_ORIGINS cannot contain '*' when credentials are enabled."
            )

        if self.APP_ENV == "production":
            password = self.ADMIN_PASSWORD.strip()
            if password == "change-me" or len(password) < 12:
                raise ValueError(
                    "Production ADMIN_PASSWORD must be explicitly set and contain "
                    "at least 12 characters."
                )
        return self

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",          # 忽略 .env 中与 Settings 无关的前端变量（如 NEXT_PUBLIC_*）
        hide_input_in_errors=True,
    )


@lru_cache
def get_settings() -> Settings:
    """返回全局单例 Settings，避免重复解析环境变量。"""
    return Settings()
