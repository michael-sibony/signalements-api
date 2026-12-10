from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from signalements.config import Settings
from signalements.db import create_db_engine
from signalements.main import create_app
from tests.integration.conftest import API, Entetes


def test_sante(client: TestClient) -> None:
    reponse = client.get("/health")
    assert reponse.status_code == 200
    assert reponse.json() == {"statut": "ok", "base_de_donnees": "ok", "version": "1.0.0"}
    assert client.get("/health/live").json() == {"statut": "ok"}


def test_sante_degradee_si_base_injoignable(settings: Settings) -> None:
    moteur = create_db_engine("sqlite+pysqlite:////dossier/inexistant/base.sqlite")
    with TestClient(create_app(settings, engine=moteur)) as client:
        reponse = client.get("/health")
    assert reponse.status_code == 503
    assert reponse.json()["base_de_donnees"] == "indisponible"


def test_metriques_prometheus(
    client: TestClient, entetes_agent: Entetes, creer_signalement: Any
) -> None:
    creer_signalement(entetes_agent, categorie="eclairage")
    reponse = client.get("/metrics")
    assert reponse.status_code == 200
    assert reponse.headers["content-type"].startswith("text/plain")
    texte = reponse.text
    assert 'signalements_crees_total{categorie="eclairage"}' in texte
    assert 'route="/api/v1/signalements"' in texte  # gabarit, pas le chemin réel
    assert "http_request_duration_seconds_bucket" in texte
    assert 'connexions_total{resultat="succes"}' in texte


def test_identifiant_de_requete(client: TestClient) -> None:
    fourni = client.get("/health/live", headers={"X-Request-ID": "trace-42"})
    assert fourni.headers["x-request-id"] == "trace-42"
    genere = client.get("/health/live", headers={"X-Request-ID": "<script>alert(1)</script>"})
    assert genere.headers["x-request-id"] != "<script>alert(1)</script>"
    assert len(genere.headers["x-request-id"]) == 32


def test_route_inconnue_au_format_probleme(client: TestClient) -> None:
    reponse = client.get(f"{API}/inexistant")
    assert reponse.status_code == 404
    assert reponse.headers["content-type"] == "application/problem+json"
    assert reponse.json()["code"] == "http_404"


def test_documentation_openapi(client: TestClient) -> None:
    schema = client.get("/openapi.json").json()
    assert schema["info"]["title"] == "API Signalements"
    assert f"{API}/signalements/{{signalement_id}}/statut" in schema["paths"]
    assert client.get("/docs").status_code == 200
