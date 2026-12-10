"""Fixtures des tests d'intégration : application, client HTTP, comptes et jetons."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from signalements.config import Settings
from signalements.db import Base
from signalements.domain import Role
from signalements.main import create_app
from signalements.models import Utilisateur
from signalements.security import hacher_mot_de_passe

MOT_DE_PASSE = "Mot-de-passe-solide-2026"
API = "/api/v1"

Entetes = dict[str, str]


@pytest.fixture(autouse=True)
def _base_videe(engine: Engine) -> Iterator[None]:
    yield
    with engine.begin() as connexion:
        for table in reversed(Base.metadata.sorted_tables):
            connexion.execute(table.delete())


@pytest.fixture
def app(settings: Settings, engine: Engine) -> FastAPI:
    return create_app(settings, engine=engine)


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as client_http:
        yield client_http


@pytest.fixture
def creer_compte(engine: Engine) -> Callable[..., Utilisateur]:
    def _creer(email: str, role: Role = Role.AGENT, *, actif: bool = True) -> Utilisateur:
        with Session(engine, expire_on_commit=False) as session:
            utilisateur = Utilisateur(
                email=email,
                nom_complet=email.partition("@")[0].replace(".", " ").title(),
                mot_de_passe_hash=hacher_mot_de_passe(MOT_DE_PASSE),
                role=role,
                actif=actif,
            )
            session.add(utilisateur)
            session.commit()
            return utilisateur

    return _creer


@pytest.fixture
def connecter(client: TestClient) -> Callable[[str], Entetes]:
    def _connecter(email: str) -> Entetes:
        reponse = client.post(
            f"{API}/auth/connexion", json={"email": email, "mot_de_passe": MOT_DE_PASSE}
        )
        assert reponse.status_code == 200, reponse.text
        return {"Authorization": f"Bearer {reponse.json()['access_token']}"}

    return _connecter


@pytest.fixture
def admin(creer_compte: Callable[..., Utilisateur]) -> Utilisateur:
    return creer_compte("admin@example.org", Role.ADMINISTRATEUR)


@pytest.fixture
def agent(creer_compte: Callable[..., Utilisateur]) -> Utilisateur:
    return creer_compte("agent.voirie@example.org")


@pytest.fixture
def autre_agent(creer_compte: Callable[..., Utilisateur]) -> Utilisateur:
    return creer_compte("agent.proprete@example.org")


@pytest.fixture
def entetes_admin(admin: Utilisateur, connecter: Callable[[str], Entetes]) -> Entetes:
    return connecter(admin.email)


@pytest.fixture
def entetes_agent(agent: Utilisateur, connecter: Callable[[str], Entetes]) -> Entetes:
    return connecter(agent.email)


@pytest.fixture
def entetes_autre_agent(autre_agent: Utilisateur, connecter: Callable[[str], Entetes]) -> Entetes:
    return connecter(autre_agent.email)


def corps_signalement(**surcharge: Any) -> dict[str, Any]:
    return {
        "titre": "Nid-de-poule devant l'école",
        "description": "Trou d'environ 30 cm sur la voie de droite.",
        "categorie": "voirie",
        "priorite": "haute",
        "adresse": "8 avenue des Tilleuls",
        "latitude": 45.764,
        "longitude": 4.8357,
        **surcharge,
    }


@pytest.fixture
def creer_signalement(client: TestClient) -> Callable[..., dict[str, Any]]:
    def _creer(entetes: Entetes, **surcharge: Any) -> dict[str, Any]:
        reponse = client.post(
            f"{API}/signalements", json=corps_signalement(**surcharge), headers=entetes
        )
        assert reponse.status_code == 201, reponse.text
        donnees: dict[str, Any] = reponse.json()
        return donnees

    return _creer
