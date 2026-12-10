"""Dépendances FastAPI : session de base de données, configuration, utilisateur authentifié."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session, sessionmaker

from signalements.config import Settings
from signalements.domain import Role
from signalements.errors import AccesRefuse, NonAuthentifie
from signalements.models import Utilisateur
from signalements.security import decoder_jeton

_bearer = HTTPBearer(auto_error=False, description="Jeton obtenu avec POST /api/v1/auth/connexion")


def get_settings_app(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_session(request: Request) -> Iterator[Session]:
    """Une session par requête, fermée (et annulée si besoin) à la fin du traitement."""
    fabrique: sessionmaker[Session] = request.app.state.session_factory
    with fabrique() as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings_app)]


def get_utilisateur_courant(
    session: SessionDep,
    settings: SettingsDep,
    identifiants: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> Utilisateur:
    if identifiants is None:
        msg = "Jeton d'accès manquant"
        raise NonAuthentifie(msg)
    jeton = decoder_jeton(identifiants.credentials, settings)
    utilisateur = session.get(Utilisateur, jeton.sujet)
    if utilisateur is None or not utilisateur.actif:
        msg = "Compte inconnu ou désactivé"
        raise NonAuthentifie(msg)
    return utilisateur


UtilisateurCourant = Annotated[Utilisateur, Depends(get_utilisateur_courant)]


def exiger_administrateur(utilisateur: UtilisateurCourant) -> Utilisateur:
    if utilisateur.role is not Role.ADMINISTRATEUR:
        msg = "Action réservée aux administrateurs"
        raise AccesRefuse(msg)
    return utilisateur


Administrateur = Annotated[Utilisateur, Depends(exiger_administrateur)]
