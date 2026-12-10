"""Configuration de l'application, lue depuis les variables d'environnement."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal, Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

SECRET_DEVELOPPEMENT = "secret-de-developpement-a-remplacer-en-production"  # noqa: S105 - refusé en production
LONGUEUR_MIN_SECRET = 32


class Settings(BaseSettings):
    """Paramètres de l'API.

    Chaque champ correspond à une variable d'environnement du même nom en majuscules
    (``DATABASE_URL``, ``JWT_SECRET_KEY``...). Un fichier ``.env`` est lu s'il existe.
    """

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    environment: Literal["development", "test", "production"] = "development"

    database_url: str = "postgresql+psycopg://signalements:signalements@localhost:5432/signalements"
    db_pool_size: int = Field(default=5, ge=1, le=100)
    db_max_overflow: int = Field(default=10, ge=0, le=100)

    jwt_secret_key: SecretStr = SecretStr(SECRET_DEVELOPPEMENT)
    jwt_algorithm: Literal["HS256", "HS384", "HS512"] = "HS256"
    jwt_issuer: str = "signalements-api"
    access_token_expire_minutes: int = Field(default=60, ge=1, le=24 * 60)

    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_json: bool = True

    @model_validator(mode="after")
    def _verifier_secrets_production(self) -> Self:
        if self.environment == "production":
            secret = self.jwt_secret_key.get_secret_value()
            if secret == SECRET_DEVELOPPEMENT or len(secret) < LONGUEUR_MIN_SECRET:
                msg = "JWT_SECRET_KEY doit être défini avec au moins 32 caractères en production"
                raise ValueError(msg)
        return self


@lru_cache
def get_settings() -> Settings:
    """Retourne la configuration (lue une seule fois par processus)."""
    return Settings()
