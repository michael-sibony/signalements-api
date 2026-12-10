"""Cycle de vie des signalements : création, recherche, statut, affectation, pièces jointes."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, case, func, or_, select
from sqlalchemy.orm import Session

from signalements.db import maintenant
from signalements.domain import (
    STATUTS_FIGES,
    Categorie,
    Priorite,
    Role,
    Statut,
    TypeEvenement,
    verifier_transition,
)
from signalements.errors import (
    AccesRefuse,
    Conflit,
    DonneesInvalides,
    RegleMetierViolee,
    RessourceIntrouvable,
)
from signalements.log import texte_sur
from signalements.metrics import SIGNALEMENTS_CREES, TRANSITIONS_STATUT
from signalements.models import Evenement, PieceJointe, Signalement, Utilisateur
from signalements.schemas import (
    OrdreTri,
    PieceJointeCreation,
    SignalementCreation,
    SignalementModification,
)

logger = logging.getLogger(__name__)

MAX_PIECES_JOINTES = 20


@dataclass(frozen=True, slots=True)
class FiltresSignalements:
    statuts: Sequence[Statut] = ()
    categorie: Categorie | None = None
    priorite: Priorite | None = None
    assigne_a: UUID | None = None
    texte: str | None = None
    cree_apres: datetime | None = None
    cree_avant: datetime | None = None


# --- Outils internes -------------------------------------------------------------------------


def _journaliser(
    session: Session,
    signalement: Signalement,
    auteur: Utilisateur,
    type_evenement: TypeEvenement,
    *,
    ancien_statut: Statut | None = None,
    nouveau_statut: Statut | None = None,
    commentaire: str | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    session.add(
        Evenement(
            signalement=signalement,
            auteur_id=auteur.id,
            type=type_evenement,
            ancien_statut=ancien_statut,
            nouveau_statut=nouveau_statut,
            commentaire=commentaire,
            details=details,
        )
    )


def _verifier_peut_intervenir(signalement: Signalement, utilisateur: Utilisateur) -> None:
    """Administrateur, auteur du signalement ou agent affecté."""
    if utilisateur.role is Role.ADMINISTRATEUR:
        return
    if utilisateur.id in {signalement.cree_par_id, signalement.assigne_a_id}:
        return
    msg = "Seuls l'auteur, l'agent affecté ou un administrateur peuvent agir sur ce signalement"
    raise AccesRefuse(msg)


def _verifier_modifiable(signalement: Signalement) -> None:
    if signalement.statut in STATUTS_FIGES:
        msg = f"Un signalement au statut « {signalement.statut} » ne peut plus être modifié"
        raise RegleMetierViolee(msg)


def _echapper_like(texte: str) -> str:
    return texte.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _conditions(filtres: FiltresSignalements) -> list[ColumnElement[bool]]:
    conditions: list[ColumnElement[bool]] = []
    if filtres.statuts:
        conditions.append(Signalement.statut.in_(filtres.statuts))
    if filtres.categorie is not None:
        conditions.append(Signalement.categorie == filtres.categorie)
    if filtres.priorite is not None:
        conditions.append(Signalement.priorite == filtres.priorite)
    if filtres.assigne_a is not None:
        conditions.append(Signalement.assigne_a_id == filtres.assigne_a)
    if filtres.cree_apres is not None:
        conditions.append(Signalement.cree_le >= filtres.cree_apres)
    if filtres.cree_avant is not None:
        conditions.append(Signalement.cree_le < filtres.cree_avant)
    if filtres.texte:
        motif = f"%{_echapper_like(filtres.texte)}%"
        conditions.append(
            or_(
                Signalement.titre.ilike(motif, escape="\\"),
                Signalement.description.ilike(motif, escape="\\"),
                Signalement.adresse.ilike(motif, escape="\\"),
            )
        )
    return conditions


def _ordre(tri: OrdreTri) -> list[Any]:
    rang_priorite = case(
        {priorite: priorite.rang for priorite in Priorite}, value=Signalement.priorite
    )
    criteres: dict[OrdreTri, list[Any]] = {
        OrdreTri.CREE_LE_DESC: [Signalement.cree_le.desc()],
        OrdreTri.CREE_LE: [Signalement.cree_le.asc()],
        OrdreTri.MODIFIE_LE_DESC: [Signalement.modifie_le.desc()],
        OrdreTri.MODIFIE_LE: [Signalement.modifie_le.asc()],
        OrdreTri.PRIORITE_DESC: [rang_priorite.desc(), Signalement.cree_le.desc()],
        OrdreTri.PRIORITE: [rang_priorite.asc(), Signalement.cree_le.desc()],
    }
    # L'identifiant départage les ex aequo : la pagination reste stable.
    return [*criteres[tri], Signalement.id]


# --- Cas d'utilisation -----------------------------------------------------------------------


def creer_signalement(
    session: Session, donnees: SignalementCreation, auteur: Utilisateur
) -> Signalement:
    signalement = Signalement(**donnees.model_dump(), statut=Statut.NOUVEAU, cree_par_id=auteur.id)
    session.add(signalement)
    _journaliser(
        session, signalement, auteur, TypeEvenement.CREATION, nouveau_statut=Statut.NOUVEAU
    )
    session.commit()
    SIGNALEMENTS_CREES.labels(categorie=signalement.categorie.value).inc()
    logger.info(
        "signalement créé",
        extra={"signalement_id": str(signalement.id), "categorie": signalement.categorie},
    )
    return signalement


def obtenir_signalement(session: Session, signalement_id: UUID) -> Signalement:
    signalement = session.get(Signalement, signalement_id)
    if signalement is None:
        msg = "Signalement introuvable"
        raise RessourceIntrouvable(msg)
    return signalement


def lister_signalements(
    session: Session,
    filtres: FiltresSignalements,
    *,
    page: int,
    taille: int,
    tri: OrdreTri,
) -> tuple[Sequence[Signalement], int]:
    conditions = _conditions(filtres)
    total = session.scalar(select(func.count(Signalement.id)).where(*conditions)) or 0
    elements = session.scalars(
        select(Signalement)
        .where(*conditions)
        .order_by(*_ordre(tri))
        .limit(taille)
        .offset((page - 1) * taille)
    ).all()
    return elements, total


def modifier_signalement(
    session: Session,
    signalement: Signalement,
    donnees: SignalementModification,
    auteur: Utilisateur,
) -> Signalement:
    _verifier_peut_intervenir(signalement, auteur)
    _verifier_modifiable(signalement)
    modifies = []
    for champ, valeur in donnees.model_dump(exclude_unset=True).items():
        if getattr(signalement, champ) != valeur:
            setattr(signalement, champ, valeur)
            modifies.append(champ)
    if modifies:
        _journaliser(
            session,
            signalement,
            auteur,
            TypeEvenement.MODIFICATION,
            details={"champs": sorted(modifies)},
        )
        session.commit()
    return signalement


def changer_statut(
    session: Session,
    signalement: Signalement,
    cible: Statut,
    commentaire: str | None,
    auteur: Utilisateur,
) -> Signalement:
    ancien = signalement.statut
    verifier_transition(ancien, cible, auteur.role)

    if signalement.assigne_a_id is None and cible is Statut.EN_COURS:
        if auteur.role is Role.ADMINISTRATEUR:
            msg = "Affectez un agent avant de passer le signalement en cours"
            raise RegleMetierViolee(msg)
        # Prise en charge : l'agent qui démarre le traitement en devient responsable.
        signalement.assigne_a_id = auteur.id
        _journaliser(
            session,
            signalement,
            auteur,
            TypeEvenement.AFFECTATION,
            details={"avant": None, "apres": str(auteur.id), "prise_en_charge": True},
        )
    elif auteur.role is not Role.ADMINISTRATEUR and signalement.assigne_a_id != auteur.id:
        msg = "Seul l'agent affecté peut changer le statut de ce signalement"
        raise AccesRefuse(msg)

    signalement.statut = cible
    if cible is Statut.RESOLU:
        signalement.resolu_le = maintenant()
    elif cible is not Statut.CLOS:
        signalement.resolu_le = None
    _journaliser(
        session,
        signalement,
        auteur,
        TypeEvenement.CHANGEMENT_STATUT,
        ancien_statut=ancien,
        nouveau_statut=cible,
        commentaire=commentaire,
    )
    session.commit()
    TRANSITIONS_STATUT.labels(de=ancien.value, vers=cible.value).inc()
    logger.info(
        "statut modifié",
        extra={
            "signalement_id": str(signalement.id),
            "de": ancien.value,
            "vers": texte_sur(cible.value),
            "auteur_id": str(auteur.id),
        },
    )
    return signalement


def affecter(
    session: Session,
    signalement: Signalement,
    agent_id: UUID | None,
    auteur: Utilisateur,
) -> Signalement:
    _verifier_modifiable(signalement)
    if agent_id is None and signalement.statut is Statut.EN_COURS:
        msg = "Un signalement en cours doit rester affecté à un agent"
        raise RegleMetierViolee(msg)
    if agent_id is not None:
        agent = session.get(Utilisateur, agent_id)
        if agent is None or not agent.actif:
            msg = "L'agent à affecter est introuvable ou désactivé"
            raise DonneesInvalides(msg)
    if signalement.assigne_a_id == agent_id:
        return signalement
    avant = signalement.assigne_a_id
    signalement.assigne_a_id = agent_id
    _journaliser(
        session,
        signalement,
        auteur,
        TypeEvenement.AFFECTATION,
        details={
            "avant": str(avant) if avant else None,
            "apres": str(agent_id) if agent_id else None,
        },
    )
    session.commit()
    return signalement


def ajouter_piece_jointe(
    session: Session,
    signalement: Signalement,
    donnees: PieceJointeCreation,
    auteur: Utilisateur,
) -> PieceJointe:
    _verifier_peut_intervenir(signalement, auteur)
    _verifier_modifiable(signalement)
    pieces = session.scalars(
        select(PieceJointe.empreinte_sha256).where(PieceJointe.signalement_id == signalement.id)
    ).all()
    if donnees.empreinte_sha256 in pieces:
        msg = "Ce fichier est déjà joint au signalement"
        raise Conflit(msg)
    if len(pieces) >= MAX_PIECES_JOINTES:
        msg = f"Un signalement ne peut pas avoir plus de {MAX_PIECES_JOINTES} pièces jointes"
        raise RegleMetierViolee(msg)
    piece = PieceJointe(
        **donnees.model_dump(), signalement_id=signalement.id, ajoute_par_id=auteur.id
    )
    session.add(piece)
    _journaliser(
        session,
        signalement,
        auteur,
        TypeEvenement.PIECE_JOINTE,
        details={"nom_fichier": donnees.nom_fichier, "taille_octets": donnees.taille_octets},
    )
    session.commit()
    return piece


def lister_pieces_jointes(session: Session, signalement: Signalement) -> Sequence[PieceJointe]:
    return session.scalars(
        select(PieceJointe)
        .where(PieceJointe.signalement_id == signalement.id)
        .order_by(PieceJointe.cree_le, PieceJointe.id)
    ).all()


def lister_historique(session: Session, signalement: Signalement) -> Sequence[Evenement]:
    return session.scalars(
        select(Evenement).where(Evenement.signalement_id == signalement.id).order_by(Evenement.id)
    ).all()
