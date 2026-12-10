"""Authentification : obtention d'un jeton et profil de l'utilisateur connecté."""

from __future__ import annotations

import logging

from fastapi import APIRouter
from sqlalchemy import select

from signalements.deps import SessionDep, SettingsDep, UtilisateurCourant
from signalements.errors import NonAuthentifie
from signalements.metrics import CONNEXIONS
from signalements.models import Utilisateur
from signalements.routers import PREFIXE_API, REPONSES_ERREURS
from signalements.schemas import Connexion, Jeton, UtilisateurSortie
from signalements.security import (
    creer_jeton,
    doit_rehacher,
    hacher_mot_de_passe,
    simuler_verification,
    verifier_mot_de_passe,
)

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix=f"{PREFIXE_API}/auth", tags=["authentification"], responses=REPONSES_ERREURS
)


@router.post("/connexion", summary="Obtenir un jeton d'accès")
def connexion(donnees: Connexion, session: SessionDep, settings: SettingsDep) -> Jeton:
    utilisateur = session.scalar(select(Utilisateur).where(Utilisateur.email == donnees.email))
    if utilisateur is None:
        simuler_verification(donnees.mot_de_passe)
        valide = False
    else:
        valide = (
            verifier_mot_de_passe(donnees.mot_de_passe, utilisateur.mot_de_passe_hash)
            and utilisateur.actif
        )
    if utilisateur is None or not valide:
        CONNEXIONS.labels(resultat="echec").inc()
        msg = "Identifiants invalides"
        raise NonAuthentifie(msg)

    if doit_rehacher(utilisateur.mot_de_passe_hash):
        utilisateur.mot_de_passe_hash = hacher_mot_de_passe(donnees.mot_de_passe)
        session.commit()
    jeton, duree = creer_jeton(utilisateur.id, utilisateur.role, settings)
    CONNEXIONS.labels(resultat="succes").inc()
    logger.info("connexion réussie", extra={"utilisateur_id": str(utilisateur.id)})
    return Jeton(access_token=jeton, expire_dans=duree)


@router.get("/moi", summary="Profil de l'utilisateur connecté")
def moi(utilisateur: UtilisateurCourant) -> UtilisateurSortie:
    return UtilisateurSortie.model_validate(utilisateur)
