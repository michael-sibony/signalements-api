"""Routes des signalements, de leur historique et de leurs pièces jointes."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import AwareDatetime

from signalements.deps import Administrateur, SessionDep, UtilisateurCourant
from signalements.domain import Categorie, Priorite, Statut, transitions_possibles
from signalements.models import Signalement, Utilisateur
from signalements.routers import PREFIXE_API, REPONSES_ERREURS
from signalements.schemas import (
    Affectation,
    ChangementStatut,
    EvenementSortie,
    OrdreTri,
    Page,
    PieceJointeCreation,
    PieceJointeSortie,
    Probleme,
    SignalementCreation,
    SignalementDetail,
    SignalementModification,
    SignalementSortie,
)
from signalements.services import signalements as service

router = APIRouter(
    prefix=f"{PREFIXE_API}/signalements",
    tags=["signalements"],
    responses={
        **REPONSES_ERREURS,
        404: {"model": Probleme, "description": "Signalement introuvable"},
        409: {"model": Probleme, "description": "Règle métier non respectée"},
    },
)


def _detail(signalement: Signalement, utilisateur: Utilisateur) -> SignalementDetail:
    return SignalementDetail.model_validate(
        {
            **SignalementSortie.model_validate(signalement).model_dump(),
            "transitions_possibles": transitions_possibles(signalement.statut, utilisateur.role),
        }
    )


@router.post("", status_code=201, summary="Créer un signalement")
def creer(
    donnees: SignalementCreation, session: SessionDep, utilisateur: UtilisateurCourant
) -> SignalementDetail:
    return _detail(service.creer_signalement(session, donnees, utilisateur), utilisateur)


@router.get("", summary="Rechercher des signalements (filtres, tri, pagination)")
def lister(
    session: SessionDep,
    _utilisateur: UtilisateurCourant,
    statut: Annotated[list[Statut] | None, Query(description="Filtre (répétable)")] = None,
    categorie: Categorie | None = None,
    priorite: Priorite | None = None,
    assigne_a: UUID | None = None,
    q: Annotated[
        str | None,
        Query(min_length=2, max_length=100, description="Texte dans titre, description, adresse"),
    ] = None,
    cree_apres: AwareDatetime | None = None,
    cree_avant: AwareDatetime | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    taille: Annotated[int, Query(ge=1, le=100)] = 20,
    tri: OrdreTri = OrdreTri.CREE_LE_DESC,
) -> Page[SignalementSortie]:
    filtres = service.FiltresSignalements(
        statuts=tuple(statut or ()),
        categorie=categorie,
        priorite=priorite,
        assigne_a=assigne_a,
        texte=q,
        cree_apres=cree_apres,
        cree_avant=cree_avant,
    )
    elements, total = service.lister_signalements(
        session, filtres, page=page, taille=taille, tri=tri
    )
    return Page[SignalementSortie].construire(
        [SignalementSortie.model_validate(s) for s in elements],
        total=total,
        page=page,
        taille=taille,
    )


@router.get("/{signalement_id}", summary="Consulter un signalement")
def obtenir(
    signalement_id: UUID, session: SessionDep, utilisateur: UtilisateurCourant
) -> SignalementDetail:
    return _detail(service.obtenir_signalement(session, signalement_id), utilisateur)


@router.patch("/{signalement_id}", summary="Modifier le contenu d'un signalement")
def modifier(
    signalement_id: UUID,
    donnees: SignalementModification,
    session: SessionDep,
    utilisateur: UtilisateurCourant,
) -> SignalementDetail:
    signalement = service.obtenir_signalement(session, signalement_id)
    service.modifier_signalement(session, signalement, donnees, utilisateur)
    return _detail(signalement, utilisateur)


@router.post("/{signalement_id}/statut", summary="Changer le statut d'un signalement")
def changer_statut(
    signalement_id: UUID,
    donnees: ChangementStatut,
    session: SessionDep,
    utilisateur: UtilisateurCourant,
) -> SignalementDetail:
    signalement = service.obtenir_signalement(session, signalement_id)
    service.changer_statut(session, signalement, donnees.statut, donnees.commentaire, utilisateur)
    return _detail(signalement, utilisateur)


@router.put("/{signalement_id}/affectation", summary="Affecter un agent (administrateurs)")
def affecter(
    signalement_id: UUID,
    donnees: Affectation,
    session: SessionDep,
    admin: Administrateur,
) -> SignalementDetail:
    signalement = service.obtenir_signalement(session, signalement_id)
    service.affecter(session, signalement, donnees.agent_id, admin)
    return _detail(signalement, admin)


@router.get("/{signalement_id}/historique", summary="Historique d'un signalement")
def historique(
    signalement_id: UUID, session: SessionDep, _utilisateur: UtilisateurCourant
) -> list[EvenementSortie]:
    signalement = service.obtenir_signalement(session, signalement_id)
    return [
        EvenementSortie.model_validate(e) for e in service.lister_historique(session, signalement)
    ]


@router.post(
    "/{signalement_id}/pieces-jointes",
    status_code=201,
    summary="Déclarer une pièce jointe (métadonnées du fichier stocké)",
)
def ajouter_piece_jointe(
    signalement_id: UUID,
    donnees: PieceJointeCreation,
    session: SessionDep,
    utilisateur: UtilisateurCourant,
) -> PieceJointeSortie:
    signalement = service.obtenir_signalement(session, signalement_id)
    piece = service.ajouter_piece_jointe(session, signalement, donnees, utilisateur)
    return PieceJointeSortie.model_validate(piece)


@router.get("/{signalement_id}/pieces-jointes", summary="Lister les pièces jointes")
def lister_pieces_jointes(
    signalement_id: UUID, session: SessionDep, _utilisateur: UtilisateurCourant
) -> list[PieceJointeSortie]:
    signalement = service.obtenir_signalement(session, signalement_id)
    return [
        PieceJointeSortie.model_validate(p)
        for p in service.lister_pieces_jointes(session, signalement)
    ]
