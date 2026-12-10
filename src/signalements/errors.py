"""Erreurs applicatives, converties en réponses ``application/problem+json`` (RFC 9457)."""

from __future__ import annotations

from typing import ClassVar


class ErreurApplication(Exception):
    """Erreur prévue, renvoyée telle quelle au client avec un statut HTTP et un code stable."""

    statut_http: ClassVar[int] = 400
    code: ClassVar[str] = "requete_invalide"
    titre: ClassVar[str] = "Requête invalide"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NonAuthentifie(ErreurApplication):
    statut_http = 401
    code = "non_authentifie"
    titre = "Authentification requise"


class AccesRefuse(ErreurApplication):
    statut_http = 403
    code = "acces_refuse"
    titre = "Accès refusé"


class RessourceIntrouvable(ErreurApplication):
    statut_http = 404
    code = "ressource_introuvable"
    titre = "Ressource introuvable"


class Conflit(ErreurApplication):
    statut_http = 409
    code = "conflit"
    titre = "Conflit"


class RegleMetierViolee(ErreurApplication):
    statut_http = 409
    code = "regle_metier_violee"
    titre = "Règle métier non respectée"


class TransitionInvalide(RegleMetierViolee):
    code = "transition_invalide"
    titre = "Transition de statut invalide"


class DonneesInvalides(ErreurApplication):
    statut_http = 422
    code = "donnees_invalides"
    titre = "Données invalides"
