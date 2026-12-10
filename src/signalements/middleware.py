"""Middleware d'observabilité : identifiant de requête, journal d'accès JSON et métriques."""

from __future__ import annotations

import logging
import re
import time
from uuid import uuid4

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from signalements.log import request_id_var
from signalements.metrics import HTTP_DUREE, HTTP_REQUETES

logger = logging.getLogger("signalements.acces")

_ID_REQUETE_VALIDE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
ROUTE_INCONNUE = "<inconnue>"


def _identifiant_requete(request: Request) -> str:
    """Reprend l'en-tête X-Request-ID s'il est sûr, sinon en génère un."""
    fourni = request.headers.get("x-request-id", "")
    return fourni if _ID_REQUETE_VALIDE.fullmatch(fourni) else uuid4().hex


class MiddlewareObservabilite(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = _identifiant_requete(request)
        jeton = request_id_var.set(request_id)
        debut = time.perf_counter()
        statut = 500
        try:
            reponse = await call_next(request)
            statut = reponse.status_code
            reponse.headers["X-Request-ID"] = request_id
            return reponse
        finally:
            duree = time.perf_counter() - debut
            # Libellé = gabarit de la route (/api/v1/signalements/{signalement_id}),
            # jamais le chemin réel : la cardinalité des métriques reste bornée.
            route = getattr(request.scope.get("route"), "path", ROUTE_INCONNUE)
            HTTP_REQUETES.labels(request.method, route, str(statut)).inc()
            HTTP_DUREE.labels(request.method, route).observe(duree)
            logger.info(
                "requête traitée",
                extra={
                    "method": request.method,
                    "path": request.url.path,
                    "route": route,
                    "status": statut,
                    "duration_ms": round(duree * 1000, 2),
                },
            )
            request_id_var.reset(jeton)
