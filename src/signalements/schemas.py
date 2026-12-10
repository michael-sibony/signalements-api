"""Schémas d'entrée et de sortie de l'API (Pydantic v2)."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Any, Literal, Self
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from signalements.domain import Categorie, Priorite, Role, Statut, TypeEvenement

TAILLE_MAX_PIECE_JOINTE = 10 * 1024 * 1024  # 10 Mio
TypeMime = Literal["image/jpeg", "image/png", "image/webp", "application/pdf"]

Titre = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=200)]
Description = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)
]
Adresse = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=300)]
NomComplet = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Commentaire = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
]
Latitude = Annotated[float, Field(ge=-90, le=90)]
Longitude = Annotated[float, Field(ge=-180, le=180)]
NomFichier = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=255, pattern=r"^[^/\\\x00-\x1f]+$"
    ),
]


class Entree(BaseModel):
    """Base des schémas d'entrée : tout champ inconnu est refusé."""

    model_config = ConfigDict(extra="forbid")


class Sortie(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Probleme(BaseModel):
    """Corps d'erreur ``application/problem+json`` (RFC 9457)."""

    type: str = "about:blank"
    title: str
    status: int
    detail: str
    code: str = Field(description="Code d'erreur stable, utilisable par les clients")
    erreurs: list[dict[str, Any]] | None = None


def _verifier_paire_coordonnees(latitude: float | None, longitude: float | None) -> None:
    if (latitude is None) != (longitude is None):
        msg = "latitude et longitude doivent être renseignées ensemble"
        raise ValueError(msg)


# --- Authentification et utilisateurs --------------------------------------------------------


class Connexion(Entree):
    email: EmailStr
    mot_de_passe: Annotated[str, Field(min_length=1, max_length=128)]

    @field_validator("email")
    @classmethod
    def _normaliser_email(cls, valeur: str) -> str:
        return valeur.lower()


class Jeton(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105 - type de jeton OAuth2
    expire_dans: int = Field(description="Durée de validité du jeton, en secondes")


class UtilisateurCreation(Entree):
    email: EmailStr
    nom_complet: NomComplet
    mot_de_passe: Annotated[str, Field(min_length=12, max_length=128)]
    role: Role = Role.AGENT

    @field_validator("email")
    @classmethod
    def _normaliser_email(cls, valeur: str) -> str:
        return valeur.lower()


class UtilisateurModification(Entree):
    nom_complet: NomComplet | None = None
    role: Role | None = None
    actif: bool | None = None

    @model_validator(mode="after")
    def _verifier(self) -> Self:
        if not self.model_fields_set:
            msg = "Aucun champ à modifier"
            raise ValueError(msg)
        for champ in sorted(self.model_fields_set):
            if getattr(self, champ) is None:
                msg = f"Le champ « {champ} » ne peut pas être nul"
                raise ValueError(msg)
        return self


class UtilisateurSortie(Sortie):
    id: UUID
    email: str
    nom_complet: str
    role: Role
    actif: bool
    cree_le: datetime


# --- Signalements ----------------------------------------------------------------------------


class SignalementCreation(Entree):
    titre: Titre
    description: Description
    categorie: Categorie
    priorite: Priorite = Priorite.NORMALE
    adresse: Adresse
    latitude: Latitude | None = None
    longitude: Longitude | None = None

    @model_validator(mode="after")
    def _verifier_coordonnees(self) -> Self:
        _verifier_paire_coordonnees(self.latitude, self.longitude)
        return self


class SignalementModification(Entree):
    titre: Titre | None = None
    description: Description | None = None
    categorie: Categorie | None = None
    priorite: Priorite | None = None
    adresse: Adresse | None = None
    latitude: Latitude | None = None
    longitude: Longitude | None = None

    @model_validator(mode="after")
    def _verifier(self) -> Self:
        champs = self.model_fields_set
        if not champs:
            msg = "Aucun champ à modifier"
            raise ValueError(msg)
        for champ in sorted(champs - {"latitude", "longitude"}):
            if getattr(self, champ) is None:
                msg = f"Le champ « {champ} » ne peut pas être nul"
                raise ValueError(msg)
        if ("latitude" in champs) != ("longitude" in champs):
            msg = "latitude et longitude doivent être modifiées ensemble"
            raise ValueError(msg)
        _verifier_paire_coordonnees(self.latitude, self.longitude)
        return self


class ChangementStatut(Entree):
    statut: Statut
    commentaire: Commentaire | None = None

    @model_validator(mode="after")
    def _motif_de_rejet(self) -> Self:
        if self.statut is Statut.REJETE and not self.commentaire:
            msg = "Un commentaire est obligatoire pour rejeter un signalement"
            raise ValueError(msg)
        return self


class Affectation(Entree):
    agent_id: UUID | None = Field(
        description="Identifiant de l'agent à affecter, ou null pour retirer l'affectation"
    )


class SignalementSortie(Sortie):
    id: UUID
    titre: str
    description: str
    categorie: Categorie
    priorite: Priorite
    statut: Statut
    adresse: str
    latitude: float | None
    longitude: float | None
    cree_par_id: UUID
    assigne_a_id: UUID | None
    cree_le: datetime
    modifie_le: datetime
    resolu_le: datetime | None


class SignalementDetail(SignalementSortie):
    transitions_possibles: list[Statut] = Field(
        description="Statuts que l'utilisateur courant peut appliquer à ce signalement"
    )


class OrdreTri(StrEnum):
    CREE_LE_DESC = "-cree_le"
    CREE_LE = "cree_le"
    MODIFIE_LE_DESC = "-modifie_le"
    MODIFIE_LE = "modifie_le"
    PRIORITE_DESC = "-priorite"
    PRIORITE = "priorite"


# --- Pièces jointes et historique ------------------------------------------------------------


class PieceJointeCreation(Entree):
    nom_fichier: NomFichier
    type_mime: TypeMime
    taille_octets: Annotated[int, Field(gt=0, le=TAILLE_MAX_PIECE_JOINTE)]
    empreinte_sha256: Annotated[str, StringConstraints(pattern=r"^[0-9a-fA-F]{64}$")]
    cle_stockage: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)
    ]

    @field_validator("nom_fichier")
    @classmethod
    def _refuser_noms_speciaux(cls, valeur: str) -> str:
        if valeur in {".", ".."}:
            msg = "Nom de fichier invalide"
            raise ValueError(msg)
        return valeur

    @field_validator("empreinte_sha256")
    @classmethod
    def _normaliser_empreinte(cls, valeur: str) -> str:
        return valeur.lower()


class PieceJointeSortie(Sortie):
    id: UUID
    signalement_id: UUID
    nom_fichier: str
    type_mime: str
    taille_octets: int
    empreinte_sha256: str
    cle_stockage: str
    ajoute_par_id: UUID
    cree_le: datetime


class EvenementSortie(Sortie):
    id: int
    type: TypeEvenement
    auteur_id: UUID
    ancien_statut: Statut | None
    nouveau_statut: Statut | None
    commentaire: str | None
    details: dict[str, Any] | None
    cree_le: datetime


class Page[T](BaseModel):
    """Page de résultats."""

    elements: list[T]
    total: int = Field(description="Nombre total d'éléments correspondant aux filtres")
    page: int
    taille: int
    pages: int = Field(description="Nombre total de pages")

    @classmethod
    def construire(cls, elements: list[T], *, total: int, page: int, taille: int) -> Page[T]:
        return cls(
            elements=elements,
            total=total,
            page=page,
            taille=taille,
            pages=(total + taille - 1) // taille,
        )
