import pytest
from pydantic import ValidationError

from app.config import Settings


def test_production_rejects_default_admin_password():
    with pytest.raises(ValidationError, match="Production ADMIN_PASSWORD"):
        Settings(
            _env_file=None,
            APP_ENV="production",
            ADMIN_PASSWORD="change-me",
            CORS_ORIGINS=[],
        )


def test_production_rejects_short_admin_password():
    with pytest.raises(ValidationError, match="at least 12 characters"):
        Settings(
            _env_file=None,
            APP_ENV="production",
            ADMIN_PASSWORD="too-short",
            CORS_ORIGINS=[],
        )


def test_credentials_reject_wildcard_cors_in_every_environment():
    with pytest.raises(ValidationError, match="CORS_ORIGINS"):
        Settings(
            _env_file=None,
            CORS_ORIGINS=["*"],
            CORS_ALLOW_CREDENTIALS=True,
        )


def test_production_accepts_explicit_safe_settings():
    settings = Settings(
        _env_file=None,
        APP_ENV="production",
        ADMIN_PASSWORD="a-long-development-test-password",
        CORS_ORIGINS=["https://eaam.example.org/"],
    )

    assert settings.CORS_ORIGINS == ["https://eaam.example.org"]
