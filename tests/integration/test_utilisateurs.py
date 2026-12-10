from __future__ import annotations

from fastapi.testclient import TestClient

from signalements.models import Utilisateur
from tests.integration.conftest import API, MOT_DE_PASSE, Entetes

NOUVEAU_COMPTE = {
    "email": "Nouvel.Agent@Example.org",
    "nom_complet": "Nouvel Agent",
    "mot_de_passe": "Un-mot-de-passe-robuste",
}


def test_creation_d_un_compte_par_un_administrateur(
    client: TestClient, entetes_admin: Entetes
) -> None:
    reponse = client.post(f"{API}/utilisateurs", json=NOUVEAU_COMPTE, headers=entetes_admin)
    assert reponse.status_code == 201
    corps = reponse.json()
    assert corps["email"] == "nouvel.agent@example.org"
    assert corps["role"] == "agent"
    assert corps["actif"] is True

    connexion = client.post(
        f"{API}/auth/connexion",
        json={"email": "nouvel.agent@example.org", "mot_de_passe": "Un-mot-de-passe-robuste"},
    )
    assert connexion.status_code == 200


def test_email_deja_utilise(client: TestClient, entetes_admin: Entetes) -> None:
    assert client.post(f"{API}/utilisateurs", json=NOUVEAU_COMPTE, headers=entetes_admin)
    reponse = client.post(f"{API}/utilisateurs", json=NOUVEAU_COMPTE, headers=entetes_admin)
    assert reponse.status_code == 409
    assert reponse.json()["code"] == "conflit"


def test_un_agent_ne_peut_pas_gerer_les_comptes(client: TestClient, entetes_agent: Entetes) -> None:
    reponse = client.post(f"{API}/utilisateurs", json=NOUVEAU_COMPTE, headers=entetes_agent)
    assert reponse.status_code == 403
    assert reponse.json()["code"] == "acces_refuse"
    assert client.get(f"{API}/utilisateurs", headers=entetes_agent).status_code == 403


def test_mot_de_passe_trop_court(client: TestClient, entetes_admin: Entetes) -> None:
    reponse = client.post(
        f"{API}/utilisateurs",
        json={**NOUVEAU_COMPTE, "mot_de_passe": "court"},
        headers=entetes_admin,
    )
    assert reponse.status_code == 422
    assert reponse.json()["code"] == "validation"
    assert reponse.json()["erreurs"][0]["champ"] == "body.mot_de_passe"


def test_liste_filtree_et_paginee(
    client: TestClient,
    entetes_admin: Entetes,
    agent: Utilisateur,
    autre_agent: Utilisateur,
) -> None:
    reponse = client.get(
        f"{API}/utilisateurs", params={"role": "agent", "taille": 1}, headers=entetes_admin
    )
    assert reponse.status_code == 200
    corps = reponse.json()
    assert corps["total"] == 2
    assert corps["pages"] == 2
    assert len(corps["elements"]) == 1

    tous = client.get(f"{API}/utilisateurs", headers=entetes_admin).json()
    assert tous["total"] == 3


def test_consultation_et_compte_inconnu(
    client: TestClient, entetes_admin: Entetes, agent: Utilisateur
) -> None:
    assert client.get(f"{API}/utilisateurs/{agent.id}", headers=entetes_admin).status_code == 200
    inconnu = client.get(
        f"{API}/utilisateurs/00000000-0000-0000-0000-000000000000", headers=entetes_admin
    )
    assert inconnu.status_code == 404
    assert inconnu.json()["code"] == "ressource_introuvable"


def test_desactivation_et_changement_de_role(
    client: TestClient, entetes_admin: Entetes, agent: Utilisateur
) -> None:
    reponse = client.patch(
        f"{API}/utilisateurs/{agent.id}", json={"actif": False}, headers=entetes_admin
    )
    assert reponse.status_code == 200
    assert reponse.json()["actif"] is False
    connexion = client.post(
        f"{API}/auth/connexion", json={"email": agent.email, "mot_de_passe": MOT_DE_PASSE}
    )
    assert connexion.status_code == 401

    promotion = client.patch(
        f"{API}/utilisateurs/{agent.id}",
        json={"role": "administrateur", "actif": True},
        headers=entetes_admin,
    )
    assert promotion.json()["role"] == "administrateur"


def test_un_administrateur_ne_peut_pas_se_retirer_ses_droits(
    client: TestClient, entetes_admin: Entetes, admin: Utilisateur
) -> None:
    for modification in ({"actif": False}, {"role": "agent"}):
        reponse = client.patch(
            f"{API}/utilisateurs/{admin.id}", json=modification, headers=entetes_admin
        )
        assert reponse.status_code == 409
    renomme = client.patch(
        f"{API}/utilisateurs/{admin.id}",
        json={"nom_complet": "Admin Principal"},
        headers=entetes_admin,
    )
    assert renomme.status_code == 200
