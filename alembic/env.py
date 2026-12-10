"""Environnement Alembic : migrations exécutées sur la base définie par DATABASE_URL."""

from __future__ import annotations

from logging.config import fileConfig

from alembic import context
from sqlalchemy import Connection, create_engine, pool

from signalements import models
from signalements.config import get_settings

config = context.config

if config.config_file_name is not None and config.attributes.get("configurer_journaux", True):
    fileConfig(config.config_file_name, disable_existing_loggers=False)

# Importer les modèles enregistre les tables dans les métadonnées de la base déclarative.
target_metadata = models.Base.metadata


def _configurer(connexion: Connection) -> None:
    context.configure(
        connection=connexion,
        target_metadata=target_metadata,
        compare_type=True,
        render_as_batch=connexion.dialect.name == "sqlite",
    )
    with context.begin_transaction():
        context.run_migrations()


def executer_hors_ligne() -> None:
    """Génère le SQL sans se connecter (``alembic upgrade head --sql``)."""
    context.configure(
        url=get_settings().database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def executer_en_ligne() -> None:
    connexion_fournie: Connection | None = config.attributes.get("connection")
    if connexion_fournie is not None:
        _configurer(connexion_fournie)
        return
    moteur = create_engine(get_settings().database_url, poolclass=pool.NullPool)
    with moteur.connect() as connexion:
        _configurer(connexion)
    moteur.dispose()


if context.is_offline_mode():
    executer_hors_ligne()
else:
    executer_en_ligne()
