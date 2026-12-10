from __future__ import annotations

import json
import logging
import sys

from signalements.log import JsonFormatter, configurer_journalisation, request_id_var, texte_sur


def _enregistrement(message: str, **extra: object) -> logging.LogRecord:
    enregistrement = logging.LogRecord("test", logging.INFO, __file__, 1, message, None, None)
    for cle, valeur in extra.items():
        setattr(enregistrement, cle, valeur)
    return enregistrement


def test_format_json_avec_champs_supplementaires() -> None:
    ligne = JsonFormatter().format(_enregistrement("bonjour", signalement_id="abc", duree=1.5))
    donnees = json.loads(ligne)
    assert donnees["message"] == "bonjour"
    assert donnees["level"] == "INFO"
    assert donnees["signalement_id"] == "abc"
    assert donnees["duree"] == 1.5
    assert "timestamp" in donnees


def test_identifiant_de_requete_ajoute_automatiquement() -> None:
    jeton = request_id_var.set("req-123")
    try:
        donnees = json.loads(JsonFormatter().format(_enregistrement("x")))
    finally:
        request_id_var.reset(jeton)
    assert donnees["request_id"] == "req-123"


def test_exception_serialisee() -> None:
    try:
        raise ValueError("boum")
    except ValueError:
        enregistrement = logging.LogRecord(
            "test", logging.ERROR, __file__, 1, "échec", None, sys.exc_info()
        )
    donnees = json.loads(JsonFormatter().format(enregistrement))
    assert "ValueError: boum" in donnees["exception"]
    assert donnees["message"] == "échec"


def test_configuration_texte_ou_json() -> None:
    configurer_journalisation("DEBUG", json_output=False)
    racine = logging.getLogger()
    assert not isinstance(racine.handlers[0].formatter, JsonFormatter)
    configurer_journalisation("INFO", json_output=True)
    assert isinstance(racine.handlers[0].formatter, JsonFormatter)
    assert logging.getLogger("uvicorn.access").disabled


def test_texte_sur_retire_les_retours_a_la_ligne() -> None:
    assert texte_sur("en_cours\nFAUX ERROR injecte\r\n") == "en_cours FAUX ERROR injecte "
