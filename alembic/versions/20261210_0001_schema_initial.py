"""Schéma initial : utilisateurs, signalements, pièces jointes et historique.

Révision : 0001
Précédente : aucune
Créée le : 2026-12-10 00:15:34.920424+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "utilisateurs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("nom_complet", sa.String(length=120), nullable=False),
        sa.Column("mot_de_passe_hash", sa.String(length=255), nullable=False),
        sa.Column(
            "role",
            sa.Enum(
                "agent",
                "administrateur",
                name="role",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("actif", sa.Boolean(), nullable=False),
        sa.Column("cree_le", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_utilisateurs")),
        sa.UniqueConstraint("email", name=op.f("uq_utilisateurs_email")),
    )
    op.create_table(
        "signalements",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("titre", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column(
            "categorie",
            sa.Enum(
                "voirie",
                "eclairage",
                "proprete",
                "signalisation",
                "espaces_verts",
                "mobilier_urbain",
                "autre",
                name="categorie",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column(
            "priorite",
            sa.Enum(
                "basse",
                "normale",
                "haute",
                "urgente",
                name="priorite",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column(
            "statut",
            sa.Enum(
                "nouveau",
                "en_cours",
                "resolu",
                "rejete",
                "clos",
                name="statut",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("adresse", sa.String(length=300), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=True),
        sa.Column("longitude", sa.Float(), nullable=True),
        sa.Column("cree_par_id", sa.Uuid(), nullable=False),
        sa.Column("assigne_a_id", sa.Uuid(), nullable=True),
        sa.Column("cree_le", sa.DateTime(timezone=True), nullable=False),
        sa.Column("modifie_le", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolu_le", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "(latitude IS NULL) = (longitude IS NULL)",
            name=op.f("ck_signalements_coordonnees_completes"),
        ),
        sa.CheckConstraint(
            "latitude IS NULL OR (latitude >= -90 AND latitude <= 90)",
            name=op.f("ck_signalements_latitude_valide"),
        ),
        sa.CheckConstraint(
            "longitude IS NULL OR (longitude >= -180 AND longitude <= 180)",
            name=op.f("ck_signalements_longitude_valide"),
        ),
        sa.ForeignKeyConstraint(
            ["assigne_a_id"],
            ["utilisateurs.id"],
            name=op.f("fk_signalements_assigne_a_id_utilisateurs"),
        ),
        sa.ForeignKeyConstraint(
            ["cree_par_id"],
            ["utilisateurs.id"],
            name=op.f("fk_signalements_cree_par_id_utilisateurs"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_signalements")),
    )
    op.create_index(
        op.f("ix_signalements_assigne_a_id"), "signalements", ["assigne_a_id"], unique=False
    )
    op.create_index(op.f("ix_signalements_cree_le"), "signalements", ["cree_le"], unique=False)
    op.create_index(
        "ix_signalements_statut_cree_le", "signalements", ["statut", "cree_le"], unique=False
    )
    op.create_table(
        "evenements",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("signalement_id", sa.Uuid(), nullable=False),
        sa.Column("auteur_id", sa.Uuid(), nullable=False),
        sa.Column(
            "type",
            sa.Enum(
                "creation",
                "modification",
                "changement_statut",
                "affectation",
                "piece_jointe",
                name="type_evenement",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column(
            "ancien_statut",
            sa.Enum(
                "nouveau",
                "en_cours",
                "resolu",
                "rejete",
                "clos",
                name="ancien_statut",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=True,
        ),
        sa.Column(
            "nouveau_statut",
            sa.Enum(
                "nouveau",
                "en_cours",
                "resolu",
                "rejete",
                "clos",
                name="nouveau_statut",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=True,
        ),
        sa.Column("commentaire", sa.Text(), nullable=True),
        sa.Column("details", sa.JSON(), nullable=True),
        sa.Column("cree_le", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["auteur_id"], ["utilisateurs.id"], name=op.f("fk_evenements_auteur_id_utilisateurs")
        ),
        sa.ForeignKeyConstraint(
            ["signalement_id"],
            ["signalements.id"],
            name=op.f("fk_evenements_signalement_id_signalements"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_evenements")),
    )
    op.create_index(
        op.f("ix_evenements_signalement_id"), "evenements", ["signalement_id"], unique=False
    )
    op.create_table(
        "pieces_jointes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("signalement_id", sa.Uuid(), nullable=False),
        sa.Column("nom_fichier", sa.String(length=255), nullable=False),
        sa.Column("type_mime", sa.String(length=100), nullable=False),
        sa.Column("taille_octets", sa.Integer(), nullable=False),
        sa.Column("empreinte_sha256", sa.String(length=64), nullable=False),
        sa.Column("cle_stockage", sa.String(length=500), nullable=False),
        sa.Column("ajoute_par_id", sa.Uuid(), nullable=False),
        sa.Column("cree_le", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["ajoute_par_id"],
            ["utilisateurs.id"],
            name=op.f("fk_pieces_jointes_ajoute_par_id_utilisateurs"),
        ),
        sa.ForeignKeyConstraint(
            ["signalement_id"],
            ["signalements.id"],
            name=op.f("fk_pieces_jointes_signalement_id_signalements"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_pieces_jointes")),
        sa.UniqueConstraint(
            "signalement_id", "empreinte_sha256", name="uq_pieces_jointes_signalement_empreinte"
        ),
    )


def downgrade() -> None:
    op.drop_table("pieces_jointes")
    op.drop_index(op.f("ix_evenements_signalement_id"), table_name="evenements")
    op.drop_table("evenements")
    op.drop_index("ix_signalements_statut_cree_le", table_name="signalements")
    op.drop_index(op.f("ix_signalements_cree_le"), table_name="signalements")
    op.drop_index(op.f("ix_signalements_assigne_a_id"), table_name="signalements")
    op.drop_table("signalements")
    op.drop_table("utilisateurs")
