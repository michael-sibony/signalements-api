from __future__ import annotations

from collections.abc import Callable

from fastapi.testclient import TestClient
from sqlalchemy import Engine, update

from signalements.models import Utilisateur
from tests.integration.conftest import API, MOT_DE_PASSE, Entetes


def test_connexion_puis_profil(client: TestClient, agent: Utilisateur) -> None:
    reponse = client.post(
        f"{API}/auth/connexion", json={"email": agent.email, "mot_de_passe": MOT_DE_PASSE}
    )
    assert reponse.status_code == 200
    corps = reponse.json()
    assert corps["token_type"] == "bearer"
    assert corps["expire_dans"] == 3600

    profil = client.get(
        f"{API}/auth/moi", headers={"Authorization": f"Bearer {corps['access_token']}"}
    )
    assert profil.status_code == 200
    assert profil.json()["email"] == agent.email
    assert profil.json()["role"] == "agent"
    assert "mot_de_passe_hash" not in profil.json()


def test_email_insensible_a_la_casse(client: TestClient, agent: Utilisateur) -> None:
    reponse = client.post(
        f"{API}/auth/connexion",
        json={"email": agent.email.upper(), "mot_de_passe": MOT_DE_PASSE},
    )
    assert reponse.status_code == 200


def test_mauvais_mot_de_passe(client: TestClient, agent: Utilisateur) -> None:
    reponse = client.post(
        f"{API}/auth/connexion", json={"email": agent.email, "mot_de_passe": "faux"}
    )
    assert reponse.status_code == 401
    assert reponse.headers["content-type"] == "application/problem+json"
    assert reponse.headers["www-authenticate"] == "Bearer"
    assert reponse.json()["code"] == "non_authentifie"
    assert reponse.json()["detail"] == "Identifiants invalides"


def test_email_inconnu_meme_reponse(client: TestClient) -> None:
    reponse = client.post(
        f"{API}/auth/connexion", json={"email": "personne@example.org", "mot_de_passe": "x"}
    )
    assert reponse.status_code == 401
    assert reponse.json()["detail"] == "Identifiants invalides"


def test_compte_desactive_ne_peut_pas_se_connecter(
    client: TestClient, creer_compte: Callable[..., Utilisateur]
) -> None:
    compte = creer_compte("ancien.agent@example.org", actif=False)
    reponse = client.post(
        f"{API}/auth/connexion", json={"email": compte.email, "mot_de_passe": MOT_DE_PASSE}
    )
    assert reponse.status_code == 401


def test_jeton_absent_ou_invalide(client: TestClient) -> None:
    assert client.get(f"{API}/auth/moi").status_code == 401
    reponse = client.get(f"{API}/auth/moi", headers={"Authorization": "Bearer pas.un.jeton"})
    assert reponse.status_code == 401
    assert reponse.json()["detail"] == "Jeton d'accès invalide ou expiré"


def test_jeton_refuse_apres_desactivation_du_compte(
    client: TestClient, engine: Engine, agent: Utilisateur, entetes_agent: Entetes
) -> None:
    assert client.get(f"{API}/auth/moi", headers=entetes_agent).status_code == 200
    with engine.begin() as connexion:
        connexion.execute(update(Utilisateur).where(Utilisateur.id == agent.id).values(actif=False))
    reponse = client.get(f"{API}/auth/moi", headers=entetes_agent)
    assert reponse.status_code == 401
    assert reponse.json()["detail"] == "Compte inconnu ou désactivé"
