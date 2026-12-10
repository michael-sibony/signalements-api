from __future__ import annotations

import pytest
from pydantic import SecretStr, ValidationError

from signalements.config import Settings, get_settings


def test_secret_de_developpement_refuse_en_production() -> None:
    with pytest.raises(ValidationError, match="JWT_SECRET_KEY"):
        Settings(environment="production")


def test_secret_trop_court_refuse_en_production() -> None:
    with pytest.raises(ValidationError):
        Settings(environment="production", jwt_secret_key=SecretStr("court"))


def test_production_acceptee_avec_un_vrai_secret() -> None:
    settings = Settings(environment="production", jwt_secret_key=SecretStr("s" * 48))
    assert settings.environment == "production"


def test_lecture_des_variables_d_environnement(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "sqlite+pysqlite:///:memory:")
    monkeypatch.setenv("ACCESS_TOKEN_EXPIRE_MINUTES", "15")
    monkeypatch.setenv("LOG_JSON", "false")
    get_settings.cache_clear()
    try:
        settings = get_settings()
        assert settings.database_url == "sqlite+pysqlite:///:memory:"
        assert settings.access_token_expire_minutes == 15
        assert settings.log_json is False
    finally:
        get_settings.cache_clear()
