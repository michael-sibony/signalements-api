"""Gestion des comptes (agents et administrateurs)."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from signalements.domain import Role
from signalements.errors import Conflit, RegleMetierViolee, RessourceIntrouvable
from signalements.log import texte_sur
from signalements.models import Utilisateur
from signalements.schemas import UtilisateurCreation, UtilisateurModification
from signalements.security import hacher_mot_de_passe

logger = logging.getLogger(__name__)


def creer_utilisateur(session: Session, donnees: UtilisateurCreation) -> Utilisateur:
    existe = session.scalar(select(Utilisateur.id).where(Utilisateur.email == donnees.email))
    if existe is not None:
        msg = "Un compte existe déjà avec cet email"
        raise Conflit(msg)
    utilisateur = Utilisateur(
        email=donnees.email,
        nom_complet=donnees.nom_complet,
        mot_de_passe_hash=hacher_mot_de_passe(donnees.mot_de_passe),
        role=donnees.role,
        actif=True,
    )
    session.add(utilisateur)
    session.commit()
    logger.info(
        "compte créé", extra={"utilisateur_id": str(utilisateur.id), "role": utilisateur.role}
    )
    return utilisateur


def obtenir_utilisateur(session: Session, utilisateur_id: UUID) -> Utilisateur:
    utilisateur = session.get(Utilisateur, utilisateur_id)
    if utilisateur is None:
        msg = "Utilisateur introuvable"
        raise RessourceIntrouvable(msg)
    return utilisateur


def lister_utilisateurs(
    session: Session,
    *,
    role: Role | None,
    actif: bool | None,
    page: int,
    taille: int,
) -> tuple[Sequence[Utilisateur], int]:
    conditions = []
    if role is not None:
        conditions.append(Utilisateur.role == role)
    if actif is not None:
        conditions.append(Utilisateur.actif == actif)
    total = session.scalar(select(func.count(Utilisateur.id)).where(*conditions)) or 0
    elements = session.scalars(
        select(Utilisateur)
        .where(*conditions)
        .order_by(Utilisateur.nom_complet, Utilisateur.id)
        .limit(taille)
        .offset((page - 1) * taille)
    ).all()
    return elements, total


def modifier_utilisateur(
    session: Session,
    utilisateur: Utilisateur,
    donnees: UtilisateurModification,
    auteur: Utilisateur,
) -> Utilisateur:
    if utilisateur.id == auteur.id and (
        donnees.actif is False or donnees.role not in {None, Role.ADMINISTRATEUR}
    ):
        msg = "Un administrateur ne peut ni se désactiver ni retirer son propre rôle"
        raise RegleMetierViolee(msg)
    for champ, valeur in donnees.model_dump(exclude_unset=True).items():
        setattr(utilisateur, champ, valeur)
    session.commit()
    logger.info(
        "compte modifié",
        extra={
            "utilisateur_id": str(utilisateur.id),
            "champs": sorted(texte_sur(champ) for champ in donnees.model_fields_set),
            "auteur_id": str(auteur.id),
        },
    )
    return utilisateur
