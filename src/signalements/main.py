"""Fabrique de l'application FastAPI.

Lancement : ``uvicorn signalements.main:create_app --factory``
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import Engine
from sqlalchemy.orm import sessionmaker

from signalements import __version__
from signalements.config import Settings, get_settings
from signalements.db import create_db_engine
from signalements.handlers import enregistrer_gestionnaires
from signalements.log import configurer_journalisation
from signalements.middleware import MiddlewareObservabilite
from signalements.routers import auth, signalements, systeme, utilisateurs

logger = logging.getLogger(__name__)

DESCRIPTION = """
Gestion des signalements d'incidents sur la voie publique : création, suivi du statut,
affectation aux agents, pièces jointes (métadonnées) et historique complet.

**Authentification** : `POST /api/v1/auth/connexion` renvoie un jeton JWT à transmettre
dans l'en-tête `Authorization: Bearer <jeton>`.

**Erreurs** : toutes les erreurs suivent le format `application/problem+json` (RFC 9457)
avec un champ `code` stable.
"""

ETIQUETTES = [
    {"name": "authentification", "description": "Connexion et profil courant"},
    {"name": "signalements", "description": "Cycle de vie des signalements"},
    {"name": "utilisateurs", "description": "Comptes agents et administrateurs"},
    {"name": "système", "description": "Santé et métriques"},
]


def create_app(settings: Settings | None = None, *, engine: Engine | None = None) -> FastAPI:
    """Construit l'application. Un moteur peut être injecté (tests) ; sinon il est créé ici."""
    settings = settings or get_settings()
    configurer_journalisation(settings.log_level, json_output=settings.log_json)

    moteur_possede = engine is None
    moteur = engine or create_db_engine(
        settings.database_url,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
    )

    @asynccontextmanager
    async def cycle_de_vie(_app: FastAPI) -> AsyncIterator[None]:
        logger.info(
            "démarrage de l'API",
            extra={"version": __version__, "environnement": settings.environment},
        )
        yield
        if moteur_possede:
            moteur.dispose()
        logger.info("arrêt de l'API")

    app = FastAPI(
        title="API Signalements",
        version=__version__,
        description=DESCRIPTION,
        openapi_tags=ETIQUETTES,
        lifespan=cycle_de_vie,
        redoc_url=None,
    )
    app.state.settings = settings
    app.state.engine = moteur
    app.state.session_factory = sessionmaker(bind=moteur, expire_on_commit=False)

    app.add_middleware(MiddlewareObservabilite)
    enregistrer_gestionnaires(app)

    app.include_router(auth.router)
    app.include_router(signalements.router)
    app.include_router(utilisateurs.router)
    app.include_router(systeme.router)
    return app
