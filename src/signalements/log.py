"""Journalisation structurée au format JSON (une ligne par événement, sur la sortie standard)."""

from __future__ import annotations

import json
import logging
import sys
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

#: Identifiant de la requête HTTP en cours, ajouté automatiquement à chaque ligne de journal.
request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

_ATTRIBUTS_STANDARD = frozenset(
    vars(logging.LogRecord("", 0, "", 0, "", None, None)).keys() | {"message", "asctime"}
)


def texte_sur(valeur: object) -> str:
    """Texte sans retour à la ligne, pour journaliser une valeur venue d'une requête."""
    return str(valeur).replace("\r\n", " ").replace("\n", " ").replace("\r", " ")


class JsonFormatter(logging.Formatter):
    """Sérialise chaque enregistrement en JSON, en y ajoutant les champs passés via ``extra``."""

    def format(self, record: logging.LogRecord) -> str:
        donnees: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        request_id = request_id_var.get()
        if request_id is not None:
            donnees["request_id"] = request_id
        donnees.update(
            {
                cle: valeur
                for cle, valeur in record.__dict__.items()
                if cle not in _ATTRIBUTS_STANDARD and not cle.startswith("_")
            }
        )
        if record.exc_info:
            donnees["exception"] = self.formatException(record.exc_info)
        return json.dumps(donnees, default=str, ensure_ascii=False)


def configurer_journalisation(niveau: str = "INFO", *, json_output: bool = True) -> None:
    """Installe un unique gestionnaire sur la sortie standard pour toute l'application."""
    gestionnaire = logging.StreamHandler(sys.stdout)
    if json_output:
        gestionnaire.setFormatter(JsonFormatter())
    else:
        gestionnaire.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)-8s %(name)s - %(message)s")
        )
    racine = logging.getLogger()
    racine.handlers[:] = [gestionnaire]
    racine.setLevel(niveau)
    for nom in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        journal = logging.getLogger(nom)
        journal.handlers.clear()
        journal.propagate = True
    # Le journal d'accès d'uvicorn est remplacé par celui du middleware (plus riche, en JSON).
    logging.getLogger("uvicorn.access").disabled = True
