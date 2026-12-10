"""Langage métier et règles pures, sans dépendance à la base de données ni au framework web."""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from signalements.errors import AccesRefuse, TransitionInvalide


class Role(StrEnum):
    AGENT = "agent"
    ADMINISTRATEUR = "administrateur"


class Statut(StrEnum):
    NOUVEAU = "nouveau"
    EN_COURS = "en_cours"
    RESOLU = "resolu"
    REJETE = "rejete"
    CLOS = "clos"


class Categorie(StrEnum):
    VOIRIE = "voirie"
    ECLAIRAGE = "eclairage"
    PROPRETE = "proprete"
    SIGNALISATION = "signalisation"
    ESPACES_VERTS = "espaces_verts"
    MOBILIER_URBAIN = "mobilier_urbain"
    AUTRE = "autre"


class Priorite(StrEnum):
    BASSE = "basse"
    NORMALE = "normale"
    HAUTE = "haute"
    URGENTE = "urgente"

    @property
    def rang(self) -> int:
        """Rang croissant d'urgence, utilisé pour le tri."""
        return list(Priorite).index(self)


class TypeEvenement(StrEnum):
    CREATION = "creation"
    MODIFICATION = "modification"
    CHANGEMENT_STATUT = "changement_statut"
    AFFECTATION = "affectation"
    PIECE_JOINTE = "piece_jointe"


#: Cycle de vie d'un signalement : statut actuel -> statuts atteignables.
TRANSITIONS: Final[Mapping[Statut, frozenset[Statut]]] = MappingProxyType(
    {
        Statut.NOUVEAU: frozenset({Statut.EN_COURS, Statut.REJETE}),
        Statut.EN_COURS: frozenset({Statut.RESOLU, Statut.REJETE}),
        Statut.RESOLU: frozenset({Statut.CLOS, Statut.EN_COURS}),
        Statut.REJETE: frozenset({Statut.NOUVEAU}),
        Statut.CLOS: frozenset(),
    }
)

#: Statuts que seul un administrateur peut appliquer.
STATUTS_RESERVES_ADMINISTRATEUR: Final = frozenset({Statut.REJETE, Statut.CLOS})

#: Statuts où un signalement est figé : ni contenu, ni affectation, ni pièce jointe modifiables.
STATUTS_FIGES: Final = frozenset({Statut.REJETE, Statut.CLOS})


def _reserve_administrateur(actuel: Statut, cible: Statut) -> bool:
    return cible in STATUTS_RESERVES_ADMINISTRATEUR or actuel is Statut.REJETE


def verifier_transition(actuel: Statut, cible: Statut, role: Role) -> None:
    """Lève une erreur si le passage de ``actuel`` à ``cible`` est interdit pour ce rôle."""
    if cible not in TRANSITIONS[actuel]:
        msg = f"Passage du statut « {actuel} » au statut « {cible} » impossible"
        raise TransitionInvalide(msg)
    if role is not Role.ADMINISTRATEUR and _reserve_administrateur(actuel, cible):
        msg = f"Le passage au statut « {cible} » est réservé aux administrateurs"
        raise AccesRefuse(msg)


def transitions_possibles(actuel: Statut, role: Role) -> list[Statut]:
    """Statuts atteignables depuis ``actuel`` pour ce rôle, dans l'ordre du cycle de vie."""
    return [
        cible
        for cible in Statut
        if cible in TRANSITIONS[actuel]
        and (role is Role.ADMINISTRATEUR or not _reserve_administrateur(actuel, cible))
    ]
