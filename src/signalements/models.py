"""Modèle de données (SQLAlchemy 2, annotations typées)."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from signalements.db import Base, UTCDateTime, maintenant
from signalements.domain import Categorie, Priorite, Role, Statut, TypeEvenement


def _enum(classe: type[StrEnum], nom: str) -> SAEnum:
    """Énumération stockée en VARCHAR + contrainte CHECK (portable et simple à faire évoluer)."""
    return SAEnum(
        classe,
        name=nom,
        native_enum=False,
        create_constraint=True,
        length=32,
        validate_strings=True,
        values_callable=lambda membres: [membre.value for membre in membres],
    )


class Utilisateur(Base):
    __tablename__ = "utilisateurs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    nom_complet: Mapped[str] = mapped_column(String(120))
    mot_de_passe_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[Role] = mapped_column(_enum(Role, "role"), default=Role.AGENT)
    actif: Mapped[bool] = mapped_column(Boolean, default=True)
    cree_le: Mapped[datetime] = mapped_column(UTCDateTime, default=maintenant)


class Signalement(Base):
    __tablename__ = "signalements"
    __table_args__ = (
        CheckConstraint(
            "latitude IS NULL OR (latitude >= -90 AND latitude <= 90)", name="latitude_valide"
        ),
        CheckConstraint(
            "longitude IS NULL OR (longitude >= -180 AND longitude <= 180)",
            name="longitude_valide",
        ),
        CheckConstraint("(latitude IS NULL) = (longitude IS NULL)", name="coordonnees_completes"),
        Index("ix_signalements_statut_cree_le", "statut", "cree_le"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    titre: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    categorie: Mapped[Categorie] = mapped_column(_enum(Categorie, "categorie"))
    priorite: Mapped[Priorite] = mapped_column(
        _enum(Priorite, "priorite"), default=Priorite.NORMALE
    )
    statut: Mapped[Statut] = mapped_column(_enum(Statut, "statut"), default=Statut.NOUVEAU)
    adresse: Mapped[str] = mapped_column(String(300))
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    cree_par_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("utilisateurs.id"))
    assigne_a_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("utilisateurs.id"), index=True
    )
    cree_le: Mapped[datetime] = mapped_column(UTCDateTime, default=maintenant, index=True)
    modifie_le: Mapped[datetime] = mapped_column(
        UTCDateTime, default=maintenant, onupdate=maintenant
    )
    resolu_le: Mapped[datetime | None] = mapped_column(UTCDateTime)

    pieces_jointes: Mapped[list[PieceJointe]] = relationship(
        back_populates="signalement",
        cascade="all, delete-orphan",
        order_by="PieceJointe.cree_le",
    )
    evenements: Mapped[list[Evenement]] = relationship(
        back_populates="signalement",
        cascade="all, delete-orphan",
        order_by="Evenement.id",
    )


class PieceJointe(Base):
    """Métadonnées d'un fichier joint ; le contenu est stocké ailleurs (objet S3, GED...)."""

    __tablename__ = "pieces_jointes"
    __table_args__ = (
        UniqueConstraint(
            "signalement_id", "empreinte_sha256", name="uq_pieces_jointes_signalement_empreinte"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    signalement_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("signalements.id", ondelete="CASCADE")
    )
    nom_fichier: Mapped[str] = mapped_column(String(255))
    type_mime: Mapped[str] = mapped_column(String(100))
    taille_octets: Mapped[int] = mapped_column(Integer)
    empreinte_sha256: Mapped[str] = mapped_column(String(64))
    cle_stockage: Mapped[str] = mapped_column(String(500))
    ajoute_par_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("utilisateurs.id"))
    cree_le: Mapped[datetime] = mapped_column(UTCDateTime, default=maintenant)

    signalement: Mapped[Signalement] = relationship(back_populates="pieces_jointes")


class Evenement(Base):
    """Entrée d'historique : qui a fait quoi, quand, sur un signalement."""

    __tablename__ = "evenements"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    signalement_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("signalements.id", ondelete="CASCADE"), index=True
    )
    auteur_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("utilisateurs.id"))
    type: Mapped[TypeEvenement] = mapped_column(_enum(TypeEvenement, "type_evenement"))
    ancien_statut: Mapped[Statut | None] = mapped_column(_enum(Statut, "ancien_statut"))
    nouveau_statut: Mapped[Statut | None] = mapped_column(_enum(Statut, "nouveau_statut"))
    commentaire: Mapped[str | None] = mapped_column(Text)
    details: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    cree_le: Mapped[datetime] = mapped_column(UTCDateTime, default=maintenant)

    signalement: Mapped[Signalement] = relationship(back_populates="evenements")
