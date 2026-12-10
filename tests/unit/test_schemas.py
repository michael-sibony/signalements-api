from __future__ import annotations

import pytest
from pydantic import ValidationError

from signalements.domain import Categorie, Statut
from signalements.schemas import (
    ChangementStatut,
    Connexion,
    Page,
    PieceJointeCreation,
    SignalementCreation,
    SignalementModification,
    UtilisateurModification,
)

EMPREINTE = "a" * 64


def _signalement(**surcharge: object) -> dict[str, object]:
    return {
        "titre": "Nid-de-poule dangereux",
        "description": "Trou profond sur la chaussée",
        "categorie": "voirie",
        "adresse": "12 rue des Lilas",
        **surcharge,
    }


def test_signalement_valide_et_espaces_retires() -> None:
    signalement = SignalementCreation.model_validate(_signalement(titre="  Lampadaire éteint  "))
    assert signalement.titre == "Lampadaire éteint"
    assert signalement.categorie is Categorie.VOIRIE


@pytest.mark.parametrize(
    "surcharge",
    [
        {"latitude": 48.85},
        {"longitude": 2.35},
        {"latitude": 91, "longitude": 2.35},
        {"latitude": 48.85, "longitude": -181},
        {"titre": "ab"},
        {"categorie": "inconnue"},
        {"champ_inconnu": "x"},
    ],
)
def test_signalement_invalide(surcharge: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        SignalementCreation.model_validate(_signalement(**surcharge))


def test_modification_vide_refusee() -> None:
    with pytest.raises(ValidationError, match="Aucun champ"):
        SignalementModification.model_validate({})


def test_modification_coordonnees_partielles_refusee() -> None:
    with pytest.raises(ValidationError, match="ensemble"):
        SignalementModification.model_validate({"latitude": 48.0})


def test_modification_champ_obligatoire_a_null_refusee() -> None:
    with pytest.raises(ValidationError, match="titre"):
        SignalementModification.model_validate({"titre": None})


def test_modification_suppression_des_coordonnees_acceptee() -> None:
    modification = SignalementModification.model_validate({"latitude": None, "longitude": None})
    assert modification.model_fields_set == {"latitude", "longitude"}


def test_rejet_sans_commentaire_refuse() -> None:
    with pytest.raises(ValidationError, match="commentaire"):
        ChangementStatut.model_validate({"statut": "rejete"})
    assert ChangementStatut(statut=Statut.REJETE, commentaire="Doublon").commentaire == "Doublon"


@pytest.mark.parametrize("nom", ["../etc/passwd", "dossier\\fichier.png", "..", "a\x00b.pdf", ""])
def test_nom_de_fichier_dangereux_refuse(nom: str) -> None:
    with pytest.raises(ValidationError):
        PieceJointeCreation.model_validate(
            {
                "nom_fichier": nom,
                "type_mime": "image/png",
                "taille_octets": 10,
                "empreinte_sha256": EMPREINTE,
                "cle_stockage": "s3://bucket/cle",
            }
        )


@pytest.mark.parametrize(
    "surcharge",
    [
        {"type_mime": "application/x-msdownload"},
        {"taille_octets": 0},
        {"taille_octets": 10 * 1024 * 1024 + 1},
        {"empreinte_sha256": "xyz"},
    ],
)
def test_piece_jointe_invalide(surcharge: dict[str, object]) -> None:
    donnees = {
        "nom_fichier": "photo.jpg",
        "type_mime": "image/jpeg",
        "taille_octets": 2048,
        "empreinte_sha256": EMPREINTE,
        "cle_stockage": "s3://bucket/cle",
        **surcharge,
    }
    with pytest.raises(ValidationError):
        PieceJointeCreation.model_validate(donnees)


def test_empreinte_normalisee_en_minuscules() -> None:
    piece = PieceJointeCreation.model_validate(
        {
            "nom_fichier": "photo.jpg",
            "type_mime": "image/jpeg",
            "taille_octets": 2048,
            "empreinte_sha256": "A" * 64,
            "cle_stockage": "s3://bucket/cle",
        }
    )
    assert piece.empreinte_sha256 == EMPREINTE


def test_email_de_connexion_normalise() -> None:
    assert Connexion(email="Agent@Example.ORG", mot_de_passe="x").email == "agent@example.org"


def test_modification_utilisateur() -> None:
    with pytest.raises(ValidationError):
        UtilisateurModification.model_validate({})
    with pytest.raises(ValidationError, match="actif"):
        UtilisateurModification.model_validate({"actif": None})


@pytest.mark.parametrize(("total", "pages"), [(0, 0), (1, 1), (20, 1), (21, 2)])
def test_calcul_du_nombre_de_pages(total: int, pages: int) -> None:
    assert Page[int].construire([], total=total, page=1, taille=20).pages == pages
