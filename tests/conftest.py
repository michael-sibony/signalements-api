"""Fixtures communes.

Les tests d'intégration utilisent PostgreSQL si ``TEST_DATABASE_URL`` est défini (cas de la CI,
où le schéma est créé par les migrations Alembic), sinon une base SQLite en mémoire.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from pydantic import SecretStr
from sqlalchemy import Connection, Engine

from signalements.config import Settings
from signalements.db import Base, create_db_engine

RACINE = Path(__file__).resolve().parent.parent
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "sqlite+pysqlite:///:memory:")
EST_POSTGRES = TEST_DATABASE_URL.startswith("postgresql")


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        if "integration" in item.path.parts:
            item.add_marker(pytest.mark.integration)


def config_alembic(connexion: Connection) -> Config:
    config = Config(str(RACINE / "alembic.ini"))
    config.attributes["connection"] = connexion
    config.attributes["configurer_journaux"] = False
    return config


@pytest.fixture(scope="session")
def settings() -> Settings:
    return Settings(
        environment="test",
        database_url=TEST_DATABASE_URL,
        jwt_secret_key=SecretStr("cle-de-test-suffisamment-longue-pour-hs256"),
        log_level="WARNING",
    )


@pytest.fixture(scope="session")
def engine(settings: Settings) -> Iterator[Engine]:
    moteur = create_db_engine(settings.database_url)
    if EST_POSTGRES:
        with moteur.begin() as connexion:
            command.upgrade(config_alembic(connexion), "head")
    else:
        Base.metadata.create_all(moteur)
    yield moteur
    moteur.dispose()
