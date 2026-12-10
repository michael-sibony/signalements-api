"""Routes HTTP de l'API."""

from typing import Any

from signalements.schemas import Probleme

#: Préfixe versionné de l'API. Les routeurs le portent eux-mêmes : le gabarit complet de
#: chaque route (ex. /api/v1/signalements/{signalement_id}) sert de libellé aux métriques.
PREFIXE_API = "/api/v1"

#: Réponses d'erreur documentées dans OpenAPI pour les routes authentifiées.
REPONSES_ERREURS: dict[int | str, dict[str, Any]] = {
    401: {"model": Probleme, "description": "Jeton absent, invalide ou expiré"},
    403: {"model": Probleme, "description": "Droits insuffisants"},
    422: {"model": Probleme, "description": "Données invalides"},
}
