"""Conversion des erreurs en réponses ``application/problem+json``."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from http import HTTPStatus
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import Response

from signalements.errors import ErreurApplication, NonAuthentifie

logger = logging.getLogger(__name__)

TYPE_PROBLEME = "application/problem+json"


def reponse_probleme(
    statut: int,
    titre: str,
    detail: str,
    code: str,
    *,
    entetes: Mapping[str, str] | None = None,
    **complements: Any,
) -> JSONResponse:
    contenu: dict[str, Any] = {
        "type": "about:blank",
        "title": titre,
        "status": statut,
        "detail": detail,
        "code": code,
        **complements,
    }
    return JSONResponse(contenu, status_code=statut, media_type=TYPE_PROBLEME, headers=entetes)


async def _erreur_application(_request: Request, exc: Exception) -> Response:
    if not isinstance(exc, ErreurApplication):  # pragma: no cover - garde de typage
        raise exc
    entetes = {"WWW-Authenticate": "Bearer"} if isinstance(exc, NonAuthentifie) else None
    return reponse_probleme(exc.statut_http, exc.titre, exc.message, exc.code, entetes=entetes)


async def _erreur_validation(_request: Request, exc: Exception) -> Response:
    if not isinstance(exc, RequestValidationError):  # pragma: no cover - garde de typage
        raise exc
    erreurs = [
        {
            "champ": ".".join(str(partie) for partie in erreur["loc"]),
            "message": erreur["msg"],
            "type": erreur["type"],
        }
        for erreur in exc.errors()
    ]
    return reponse_probleme(
        422,
        "Données invalides",
        "La requête contient des données invalides",
        "validation",
        erreurs=erreurs,
    )


async def _erreur_http(_request: Request, exc: Exception) -> Response:
    if not isinstance(exc, StarletteHTTPException):  # pragma: no cover - garde de typage
        raise exc
    titre = HTTPStatus(exc.status_code).phrase
    return reponse_probleme(
        exc.status_code, titre, str(exc.detail), f"http_{exc.status_code}", entetes=exc.headers
    )


async def _erreur_integrite(_request: Request, exc: Exception) -> Response:
    logger.warning("contrainte d'intégrité violée", extra={"erreur": str(exc.__cause__ or exc)})
    return reponse_probleme(
        409, "Conflit", "L'opération viole une contrainte d'intégrité des données", "integrite"
    )


def enregistrer_gestionnaires(app: FastAPI) -> None:
    app.add_exception_handler(ErreurApplication, _erreur_application)
    app.add_exception_handler(RequestValidationError, _erreur_validation)
    app.add_exception_handler(StarletteHTTPException, _erreur_http)
    app.add_exception_handler(IntegrityError, _erreur_integrite)
