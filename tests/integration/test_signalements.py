from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient

from signalements.models import Utilisateur
from tests.integration.conftest import API, Entetes, corps_signalement

CreerSignalement = Callable[..., dict[str, Any]]


def _statut(
    client: TestClient, id_: str, entetes: Entetes, statut: str, commentaire: str | None = None
) -> Any:
    corps: dict[str, Any] = {"statut": statut}
    if commentaire:
        corps["commentaire"] = commentaire
    return client.post(f"{API}/signalements/{id_}/statut", json=corps, headers=entetes)


def _historique(client: TestClient, id_: str, entetes: Entetes) -> list[dict[str, Any]]:
    reponse = client.get(f"{API}/signalements/{id_}/historique", headers=entetes)
    assert reponse.status_code == 200
    evenements: list[dict[str, Any]] = reponse.json()
    return evenements


# --- Création et consultation ----------------------------------------------------------------


def test_creation(
    client: TestClient, entetes_agent: Entetes, agent: Utilisateur, creer_signalement: Any
) -> None:
    signalement = creer_signalement(entetes_agent)
    assert signalement["statut"] == "nouveau"
    assert signalement["cree_par_id"] == str(agent.id)
    assert signalement["assigne_a_id"] is None
    assert signalement["transitions_possibles"] == ["en_cours"]
    assert signalement["cree_le"].endswith(("Z", "+00:00"))

    historique = _historique(client, signalement["id"], entetes_agent)
    assert [e["type"] for e in historique] == ["creation"]
    assert historique[0]["nouveau_statut"] == "nouveau"


def test_creation_sans_coordonnees(entetes_agent: Entetes, creer_signalement: Any) -> None:
    signalement = creer_signalement(entetes_agent, latitude=None, longitude=None)
    assert signalement["latitude"] is None


def test_creation_invalide(client: TestClient, entetes_agent: Entetes) -> None:
    reponse = client.post(
        f"{API}/signalements",
        json=corps_signalement(categorie="inconnue", latitude=None),
        headers=entetes_agent,
    )
    assert reponse.status_code == 422
    champs = {erreur["champ"] for erreur in reponse.json()["erreurs"]}
    assert "body.categorie" in champs


def test_authentification_requise(client: TestClient) -> None:
    assert client.post(f"{API}/signalements", json=corps_signalement()).status_code == 401


def test_signalement_introuvable(client: TestClient, entetes_agent: Entetes) -> None:
    reponse = client.get(
        f"{API}/signalements/00000000-0000-0000-0000-000000000000", headers=entetes_agent
    )
    assert reponse.status_code == 404
    assert reponse.json()["detail"] == "Signalement introuvable"


# --- Recherche, filtres, tri, pagination -----------------------------------------------------


def test_pagination(client: TestClient, entetes_agent: Entetes, creer_signalement: Any) -> None:
    for numero in range(5):
        creer_signalement(entetes_agent, titre=f"Signalement {numero}")
    page = client.get(
        f"{API}/signalements", params={"taille": 2, "page": 3}, headers=entetes_agent
    ).json()
    assert page["total"] == 5
    assert page["pages"] == 3
    assert len(page["elements"]) == 1


def test_filtres_et_recherche_textuelle(
    client: TestClient, entetes_agent: Entetes, creer_signalement: Any
) -> None:
    creer_signalement(entetes_agent, titre="Lampadaire éteint", categorie="eclairage")
    creer_signalement(entetes_agent, titre="Dépôt sauvage", categorie="proprete", priorite="basse")
    creer_signalement(entetes_agent, titre="Panneau stop tordu", categorie="signalisation")

    def chercher(**params: Any) -> list[str]:
        reponse = client.get(f"{API}/signalements", params=params, headers=entetes_agent)
        assert reponse.status_code == 200, reponse.text
        return sorted(s["titre"] for s in reponse.json()["elements"])

    assert chercher(categorie="eclairage") == ["Lampadaire éteint"]
    assert chercher(priorite="basse") == ["Dépôt sauvage"]
    assert chercher(q="PANNEAU") == ["Panneau stop tordu"]
    assert chercher(q="tilleuls") == [
        "Dépôt sauvage",
        "Lampadaire éteint",
        "Panneau stop tordu",
    ]
    assert chercher(q="%%") == []  # les jokers SQL sont échappés
    assert chercher(statut=["nouveau", "en_cours"], categorie="proprete") == ["Dépôt sauvage"]
    assert chercher(statut="clos") == []


def test_tri_par_priorite(
    client: TestClient, entetes_agent: Entetes, creer_signalement: Any
) -> None:
    for priorite in ("normale", "urgente", "basse", "haute"):
        creer_signalement(entetes_agent, titre=f"Priorité {priorite}", priorite=priorite)
    elements = client.get(
        f"{API}/signalements", params={"tri": "-priorite"}, headers=entetes_agent
    ).json()["elements"]
    assert [s["priorite"] for s in elements] == ["urgente", "haute", "normale", "basse"]
    elements = client.get(
        f"{API}/signalements", params={"tri": "priorite"}, headers=entetes_agent
    ).json()["elements"]
    assert [s["priorite"] for s in elements] == ["basse", "normale", "haute", "urgente"]


def test_filtre_par_date_de_creation(
    client: TestClient, entetes_agent: Entetes, creer_signalement: Any
) -> None:
    signalement = creer_signalement(entetes_agent)
    apres = client.get(
        f"{API}/signalements",
        params={"cree_apres": "2000-01-01T00:00:00Z", "cree_avant": "2999-01-01T00:00:00Z"},
        headers=entetes_agent,
    ).json()
    assert [s["id"] for s in apres["elements"]] == [signalement["id"]]
    futur = client.get(
        f"{API}/signalements", params={"cree_apres": "2999-01-01T00:00:00Z"}, headers=entetes_agent
    ).json()
    assert futur["total"] == 0


def test_date_sans_fuseau_refusee(client: TestClient, entetes_agent: Entetes) -> None:
    reponse = client.get(
        f"{API}/signalements", params={"cree_apres": "2026-01-01T00:00:00"}, headers=entetes_agent
    )
    assert reponse.status_code == 422


# --- Cycle de vie ------------------------------------------------------------------------------


def test_cycle_de_vie_complet(
    client: TestClient,
    agent: Utilisateur,
    entetes_agent: Entetes,
    entetes_admin: Entetes,
    creer_signalement: Any,
) -> None:
    id_ = creer_signalement(entetes_agent)["id"]

    en_cours = _statut(client, id_, entetes_agent, "en_cours")
    assert en_cours.status_code == 200
    assert en_cours.json()["assigne_a_id"] == str(agent.id)  # prise en charge automatique
    assert en_cours.json()["transitions_possibles"] == ["resolu"]

    resolu = _statut(client, id_, entetes_agent, "resolu", "Rebouché à l'enrobé à froid")
    assert resolu.json()["resolu_le"] is not None

    clos = _statut(client, id_, entetes_admin, "clos")
    assert clos.status_code == 200
    assert clos.json()["resolu_le"] == resolu.json()["resolu_le"]
    assert clos.json()["transitions_possibles"] == []

    apres_cloture = _statut(client, id_, entetes_admin, "en_cours")
    assert apres_cloture.status_code == 409
    assert apres_cloture.json()["code"] == "transition_invalide"

    historique = _historique(client, id_, entetes_agent)
    assert [(e["type"], e["nouveau_statut"]) for e in historique] == [
        ("creation", "nouveau"),
        ("affectation", None),
        ("changement_statut", "en_cours"),
        ("changement_statut", "resolu"),
        ("changement_statut", "clos"),
    ]
    assert historique[1]["details"]["prise_en_charge"] is True
    assert historique[3]["commentaire"] == "Rebouché à l'enrobé à froid"


def test_reouverture_efface_la_date_de_resolution(
    client: TestClient, entetes_agent: Entetes, creer_signalement: Any
) -> None:
    id_ = creer_signalement(entetes_agent)["id"]
    _statut(client, id_, entetes_agent, "en_cours")
    _statut(client, id_, entetes_agent, "resolu")
    rouvert = _statut(client, id_, entetes_agent, "en_cours", "Le trou s'est rouvert")
    assert rouvert.status_code == 200
    assert rouvert.json()["resolu_le"] is None


def test_rejet_reserve_aux_administrateurs_et_motive(
    client: TestClient, entetes_agent: Entetes, entetes_admin: Entetes, creer_signalement: Any
) -> None:
    id_ = creer_signalement(entetes_agent)["id"]
    assert _statut(client, id_, entetes_agent, "rejete", "Doublon").status_code == 403
    assert _statut(client, id_, entetes_admin, "rejete").status_code == 422

    rejete = _statut(client, id_, entetes_admin, "rejete", "Doublon du signalement précédent")
    assert rejete.status_code == 200
    assert rejete.json()["transitions_possibles"] == ["nouveau"]

    modification = client.patch(
        f"{API}/signalements/{id_}", json={"titre": "Nouveau titre"}, headers=entetes_admin
    )
    assert modification.status_code == 409

    remis = _statut(client, id_, entetes_admin, "nouveau")
    assert remis.status_code == 200


def test_seul_l_agent_affecte_change_le_statut(
    client: TestClient,
    entetes_agent: Entetes,
    entetes_autre_agent: Entetes,
    creer_signalement: Any,
) -> None:
    id_ = creer_signalement(entetes_agent)["id"]
    _statut(client, id_, entetes_agent, "en_cours")
    reponse = _statut(client, id_, entetes_autre_agent, "resolu")
    assert reponse.status_code == 403


def test_un_administrateur_doit_affecter_avant_de_passer_en_cours(
    client: TestClient, entetes_admin: Entetes, creer_signalement: Any
) -> None:
    id_ = creer_signalement(entetes_admin)["id"]
    reponse = _statut(client, id_, entetes_admin, "en_cours")
    assert reponse.status_code == 409
    assert reponse.json()["code"] == "regle_metier_violee"


def test_statut_inconnu(client: TestClient, entetes_agent: Entetes, creer_signalement: Any) -> None:
    id_ = creer_signalement(entetes_agent)["id"]
    assert _statut(client, id_, entetes_agent, "archive").status_code == 422


# --- Affectation ------------------------------------------------------------------------------


def test_affectation_par_un_administrateur(
    client: TestClient,
    agent: Utilisateur,
    autre_agent: Utilisateur,
    entetes_agent: Entetes,
    entetes_admin: Entetes,
    entetes_autre_agent: Entetes,
    creer_signalement: Any,
) -> None:
    id_ = creer_signalement(entetes_agent)["id"]
    url = f"{API}/signalements/{id_}/affectation"

    refus = client.put(url, json={"agent_id": str(autre_agent.id)}, headers=entetes_agent)
    assert refus.status_code == 403

    affecte = client.put(url, json={"agent_id": str(autre_agent.id)}, headers=entetes_admin)
    assert affecte.status_code == 200
    assert affecte.json()["assigne_a_id"] == str(autre_agent.id)
    client.put(url, json={"agent_id": str(autre_agent.id)}, headers=entetes_admin)  # idempotent

    assert _statut(client, id_, entetes_agent, "en_cours").status_code == 403
    assert _statut(client, id_, entetes_autre_agent, "en_cours").status_code == 200

    retrait = client.put(url, json={"agent_id": None}, headers=entetes_admin)
    assert retrait.status_code == 409  # un signalement en cours reste affecté

    affectations = [
        e for e in _historique(client, id_, entetes_admin) if e["type"] == "affectation"
    ]
    assert len(affectations) == 1
    assert affectations[0]["details"] == {"avant": None, "apres": str(autre_agent.id)}


def test_affectation_a_un_agent_inexistant_ou_desactive(
    client: TestClient,
    entetes_admin: Entetes,
    creer_compte: Callable[..., Utilisateur],
    creer_signalement: Any,
) -> None:
    id_ = creer_signalement(entetes_admin)["id"]
    url = f"{API}/signalements/{id_}/affectation"
    inconnu = client.put(
        url, json={"agent_id": "00000000-0000-0000-0000-000000000000"}, headers=entetes_admin
    )
    assert inconnu.status_code == 422
    inactif = creer_compte("parti@example.org", actif=False)
    assert (
        client.put(url, json={"agent_id": str(inactif.id)}, headers=entetes_admin).status_code
        == 422
    )


def test_retrait_d_affectation(
    client: TestClient, agent: Utilisateur, entetes_admin: Entetes, creer_signalement: Any
) -> None:
    id_ = creer_signalement(entetes_admin)["id"]
    url = f"{API}/signalements/{id_}/affectation"
    client.put(url, json={"agent_id": str(agent.id)}, headers=entetes_admin)
    retrait = client.put(url, json={"agent_id": None}, headers=entetes_admin)
    assert retrait.status_code == 200
    assert retrait.json()["assigne_a_id"] is None


# --- Modification ----------------------------------------------------------------------------


def test_modification_par_l_auteur_tracee(
    client: TestClient, entetes_agent: Entetes, creer_signalement: Any
) -> None:
    id_ = creer_signalement(entetes_agent)["id"]
    reponse = client.patch(
        f"{API}/signalements/{id_}",
        json={"priorite": "urgente", "titre": "Nid-de-poule très profond"},
        headers=entetes_agent,
    )
    assert reponse.status_code == 200
    assert reponse.json()["priorite"] == "urgente"
    assert reponse.json()["modifie_le"] >= reponse.json()["cree_le"]

    sans_changement = client.patch(
        f"{API}/signalements/{id_}", json={"priorite": "urgente"}, headers=entetes_agent
    )
    assert sans_changement.status_code == 200

    modifications = [
        e for e in _historique(client, id_, entetes_agent) if e["type"] == "modification"
    ]
    assert len(modifications) == 1
    assert modifications[0]["details"] == {"champs": ["priorite", "titre"]}


def test_modification_interdite_a_un_tiers(
    client: TestClient,
    entetes_agent: Entetes,
    entetes_autre_agent: Entetes,
    creer_signalement: Any,
) -> None:
    id_ = creer_signalement(entetes_agent)["id"]
    reponse = client.patch(
        f"{API}/signalements/{id_}", json={"titre": "Piratage"}, headers=entetes_autre_agent
    )
    assert reponse.status_code == 403


def test_suppression_des_coordonnees(
    client: TestClient, entetes_agent: Entetes, creer_signalement: Any
) -> None:
    id_ = creer_signalement(entetes_agent)["id"]
    reponse = client.patch(
        f"{API}/signalements/{id_}",
        json={"latitude": None, "longitude": None},
        headers=entetes_agent,
    )
    assert reponse.status_code == 200
    assert reponse.json()["latitude"] is None


# --- Pièces jointes --------------------------------------------------------------------------


def _piece(numero: int = 0, **surcharge: Any) -> dict[str, Any]:
    return {
        "nom_fichier": f"photo-{numero}.jpg",
        "type_mime": "image/jpeg",
        "taille_octets": 245_760,
        "empreinte_sha256": f"{numero:064x}",
        "cle_stockage": f"signalements/2026/photo-{numero}.jpg",
        **surcharge,
    }


def test_pieces_jointes(
    client: TestClient, agent: Utilisateur, entetes_agent: Entetes, creer_signalement: Any
) -> None:
    id_ = creer_signalement(entetes_agent)["id"]
    url = f"{API}/signalements/{id_}/pieces-jointes"

    ajout = client.post(url, json=_piece(1), headers=entetes_agent)
    assert ajout.status_code == 201
    assert ajout.json()["ajoute_par_id"] == str(agent.id)

    doublon = client.post(url, json=_piece(1, nom_fichier="copie.jpg"), headers=entetes_agent)
    assert doublon.status_code == 409

    liste = client.get(url, headers=entetes_agent).json()
    assert [p["nom_fichier"] for p in liste] == ["photo-1.jpg"]
    assert any(e["type"] == "piece_jointe" for e in _historique(client, id_, entetes_agent))


def test_pieces_jointes_limitees(
    client: TestClient, entetes_agent: Entetes, creer_signalement: Any
) -> None:
    id_ = creer_signalement(entetes_agent)["id"]
    url = f"{API}/signalements/{id_}/pieces-jointes"
    for numero in range(20):
        assert client.post(url, json=_piece(numero), headers=entetes_agent).status_code == 201
    assert client.post(url, json=_piece(99), headers=entetes_agent).status_code == 409


@pytest.mark.parametrize("statut_final", ["clos", "rejete"])
def test_pas_de_piece_jointe_sur_un_signalement_fige(
    client: TestClient,
    statut_final: str,
    agent: Utilisateur,
    entetes_agent: Entetes,
    entetes_admin: Entetes,
    creer_signalement: Any,
) -> None:
    id_ = creer_signalement(entetes_agent)["id"]
    if statut_final == "clos":
        _statut(client, id_, entetes_agent, "en_cours")
        _statut(client, id_, entetes_agent, "resolu")
        _statut(client, id_, entetes_admin, "clos")
    else:
        _statut(client, id_, entetes_admin, "rejete", "Hors périmètre communal")
    reponse = client.post(
        f"{API}/signalements/{id_}/pieces-jointes", json=_piece(), headers=entetes_agent
    )
    assert reponse.status_code == 409
    affectation = client.put(
        f"{API}/signalements/{id_}/affectation",
        json={"agent_id": str(agent.id)},
        headers=entetes_admin,
    )
    assert affectation.status_code == 409
