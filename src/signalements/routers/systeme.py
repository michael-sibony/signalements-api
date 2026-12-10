"""Routes techniques : santé et métriques Prometheus."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError
from starlette.responses import Response

from signalements import __version__

logger = logging.getLogger(__name__)

router = APIRouter(tags=["système"])


@router.get("/health/live", summary="Vivacité du processus (sans dépendance externe)")
def vivacite() -> dict[str, str]:
    return {"statut": "ok"}


@router.get(
    "/health",
    summary="Santé de l'API et de la base de données",
    responses={503: {"description": "Base de données indisponible"}},
)
def sante(request: Request) -> JSONResponse:
    moteur: Engine = request.app.state.engine
    try:
        with moteur.connect() as connexion:
            connexion.execute(text("SELECT 1"))
        base = "ok"
    except SQLAlchemyError:
        logger.warning("base de données injoignable", exc_info=True)
        base = "indisponible"
    disponible = base == "ok"
    return JSONResponse(
        {
            "statut": "ok" if disponible else "degrade",
            "base_de_donnees": base,
            "version": __version__,
        },
        status_code=200 if disponible else 503,
    )


@router.get("/metrics", include_in_schema=False)
def metriques() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
