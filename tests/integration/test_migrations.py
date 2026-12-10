"""Vérifie que les migrations Alembic s'appliquent, se défont et collent aux modèles."""

from __future__ import annotations

import pytest
from alembic import command
from sqlalchemy import Engine, inspect

from tests.conftest import EST_POSTGRES, config_alembic

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(not EST_POSTGRES, reason="nécessite PostgreSQL (TEST_DATABASE_URL)"),
]


def test_aller_retour_des_migrations_et_absence_d_ecart(engine: Engine) -> None:
    with engine.begin() as connexion:
        config = config_alembic(connexion)
        command.downgrade(config, "base")
        assert set(inspect(connexion).get_table_names()) <= {"alembic_version"}
        command.upgrade(config, "head")
        # Échoue si les modèles SQLAlchemy et les migrations divergent.
        command.check(config)
    tables = set(inspect(engine).get_table_names())
    assert {"utilisateurs", "signalements", "pieces_jointes", "evenements"} <= tables
