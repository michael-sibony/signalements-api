"""Administration des comptes (réservé aux administrateurs)."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query

from signalements.deps import Administrateur, SessionDep
from signalements.domain import Role
from signalements.routers import PREFIXE_API, REPONSES_ERREURS
from signalements.schemas import (
    Page,
    UtilisateurCreation,
    UtilisateurModification,
    UtilisateurSortie,
)
from signalements.services import utilisateurs as service

router = APIRouter(
    prefix=f"{PREFIXE_API}/utilisateurs", tags=["utilisateurs"], responses=REPONSES_ERREURS
)


@router.post("", status_code=201, summary="Créer un compte")
def creer(
    donnees: UtilisateurCreation, session: SessionDep, _admin: Administrateur
) -> UtilisateurSortie:
    return UtilisateurSortie.model_validate(service.creer_utilisateur(session, donnees))


@router.get("", summary="Lister les comptes")
def lister(
    session: SessionDep,
    _admin: Administrateur,
    role: Role | None = None,
    actif: bool | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    taille: Annotated[int, Query(ge=1, le=100)] = 20,
) -> Page[UtilisateurSortie]:
    elements, total = service.lister_utilisateurs(
        session, role=role, actif=actif, page=page, taille=taille
    )
    return Page[UtilisateurSortie].construire(
        [UtilisateurSortie.model_validate(u) for u in elements],
        total=total,
        page=page,
        taille=taille,
    )


@router.get("/{utilisateur_id}", summary="Consulter un compte")
def obtenir(utilisateur_id: UUID, session: SessionDep, _admin: Administrateur) -> UtilisateurSortie:
    return UtilisateurSortie.model_validate(service.obtenir_utilisateur(session, utilisateur_id))


@router.patch("/{utilisateur_id}", summary="Modifier un compte (nom, rôle, activation)")
def modifier(
    utilisateur_id: UUID,
    donnees: UtilisateurModification,
    session: SessionDep,
    admin: Administrateur,
) -> UtilisateurSortie:
    utilisateur = service.obtenir_utilisateur(session, utilisateur_id)
    return UtilisateurSortie.model_validate(
        service.modifier_utilisateur(session, utilisateur, donnees, admin)
    )
