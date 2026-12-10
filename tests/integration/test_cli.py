from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from signalements.cli import VARIABLE_MOT_DE_PASSE, main
from signalements.config import get_settings
from signalements.db import Base, create_db_engine


@pytest.fixture
def base_fichier(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    url = f"sqlite+pysqlite:///{(tmp_path / 'cli.sqlite').as_posix()}"
    moteur = create_db_engine(url)
    Base.metadata.create_all(moteur)
    moteur.dispose()
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv(VARIABLE_MOT_DE_PASSE, "Mot-de-passe-administrateur")
    get_settings.cache_clear()
    yield url
    get_settings.cache_clear()


def test_creation_d_un_administrateur(
    base_fichier: str, capsys: pytest.CaptureFixture[str]
) -> None:
    arguments = ["creer-utilisateur", "--email", "chef@example.org", "--nom", "Chef de service"]
    assert main(arguments) == 0
    assert "chef@example.org (administrateur)" in capsys.readouterr().out
    assert main(arguments) == 1
    assert "existe déjà" in capsys.readouterr().err


def test_donnees_invalides(base_fichier: str, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["creer-utilisateur", "--email", "pas-un-email", "--nom", "X"]) == 2
    assert "email" in capsys.readouterr().err
