"""Commandes d'administration : ``signalements-cli creer-utilisateur --email ... --role ...``."""

from __future__ import annotations

import argparse
import getpass
import os
import sys
from collections.abc import Sequence

from pydantic import ValidationError
from sqlalchemy.orm import Session

from signalements.config import get_settings
from signalements.db import create_db_engine
from signalements.domain import Role
from signalements.errors import Conflit
from signalements.schemas import UtilisateurCreation
from signalements.services.utilisateurs import creer_utilisateur

VARIABLE_MOT_DE_PASSE = "SIGNALEMENTS_MOT_DE_PASSE"


def _analyseur() -> argparse.ArgumentParser:
    analyseur = argparse.ArgumentParser(
        prog="signalements-cli", description="Administration de l'API Signalements"
    )
    commandes = analyseur.add_subparsers(dest="commande", required=True)
    creation = commandes.add_parser("creer-utilisateur", help="Créer un compte")
    creation.add_argument("--email", required=True)
    creation.add_argument("--nom", required=True, help="Nom complet")
    creation.add_argument(
        "--role", choices=[r.value for r in Role], default=Role.ADMINISTRATEUR.value
    )
    creation.epilog = (
        f"Mot de passe lu dans la variable {VARIABLE_MOT_DE_PASSE}, sinon demandé au clavier."
    )
    return analyseur


def main(argv: Sequence[str] | None = None) -> int:
    arguments = _analyseur().parse_args(argv)
    mot_de_passe = os.environ.get(VARIABLE_MOT_DE_PASSE) or getpass.getpass("Mot de passe : ")
    try:
        donnees = UtilisateurCreation(
            email=arguments.email,
            nom_complet=arguments.nom,
            mot_de_passe=mot_de_passe,
            role=Role(arguments.role),
        )
    except ValidationError as exc:
        for erreur in exc.errors():
            print(f"Erreur : {erreur['loc'][0]} - {erreur['msg']}", file=sys.stderr)
        return 2

    settings = get_settings()
    moteur = create_db_engine(settings.database_url)
    try:
        with Session(moteur, expire_on_commit=False) as session:
            utilisateur = creer_utilisateur(session, donnees)
    except Conflit as exc:
        print(f"Erreur : {exc.message}", file=sys.stderr)
        return 1
    finally:
        moteur.dispose()
    print(f"Compte créé : {utilisateur.email} ({utilisateur.role}) - id {utilisateur.id}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
