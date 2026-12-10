from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest
from pydantic import SecretStr

from signalements.config import Settings
from signalements.domain import Role
from signalements.errors import NonAuthentifie
from signalements.security import (
    creer_jeton,
    decoder_jeton,
    doit_rehacher,
    hacher_mot_de_passe,
    simuler_verification,
    verifier_mot_de_passe,
)

SETTINGS = Settings(
    environment="test",
    jwt_secret_key=SecretStr("cle-de-test-suffisamment-longue-pour-hs256"),
    access_token_expire_minutes=30,
)


def test_hachage_argon2_et_verification() -> None:
    empreinte = hacher_mot_de_passe("Correct-Cheval-Batterie-42")
    assert empreinte.startswith("$argon2id$")
    assert verifier_mot_de_passe("Correct-Cheval-Batterie-42", empreinte)
    assert not verifier_mot_de_passe("mauvais", empreinte)
    assert not doit_rehacher(empreinte)


def test_empreinte_corrompue_refusee_sans_exception() -> None:
    assert not verifier_mot_de_passe("x", "pas-une-empreinte")
    simuler_verification("nimporte-quoi")  # ne lève rien


def test_jeton_aller_retour() -> None:
    sujet = uuid4()
    jeton, duree = creer_jeton(sujet, Role.AGENT, SETTINGS)
    assert duree == 30 * 60
    decode = decoder_jeton(jeton, SETTINGS)
    assert decode.sujet == sujet
    assert decode.role is Role.AGENT
    assert decode.expire_le > datetime.now(UTC)


def test_jeton_expire_refuse() -> None:
    il_y_a_deux_heures = datetime.now(UTC) - timedelta(hours=2)
    jeton, _ = creer_jeton(uuid4(), Role.AGENT, SETTINGS, instant=il_y_a_deux_heures)
    with pytest.raises(NonAuthentifie):
        decoder_jeton(jeton, SETTINGS)


def test_jeton_signe_avec_une_autre_cle_refuse() -> None:
    autre = SETTINGS.model_copy(update={"jwt_secret_key": SecretStr("b" * 40)})
    jeton, _ = creer_jeton(uuid4(), Role.ADMINISTRATEUR, autre)
    with pytest.raises(NonAuthentifie):
        decoder_jeton(jeton, SETTINGS)


def test_jeton_d_un_autre_emetteur_refuse() -> None:
    autre = SETTINGS.model_copy(update={"jwt_issuer": "autre-service"})
    jeton, _ = creer_jeton(uuid4(), Role.AGENT, autre)
    with pytest.raises(NonAuthentifie):
        decoder_jeton(jeton, SETTINGS)


def test_algorithme_none_refuse() -> None:
    charge = {"sub": str(uuid4()), "role": "administrateur", "iss": SETTINGS.jwt_issuer}
    jeton = jwt.encode(charge, key=None, algorithm="none")
    with pytest.raises(NonAuthentifie):
        decoder_jeton(jeton, SETTINGS)


def test_jeton_avec_role_inconnu_refuse() -> None:
    maintenant = datetime.now(UTC)
    charge = {
        "sub": str(uuid4()),
        "role": "super-utilisateur",
        "iss": SETTINGS.jwt_issuer,
        "iat": maintenant,
        "exp": maintenant + timedelta(minutes=5),
    }
    jeton = jwt.encode(charge, SETTINGS.jwt_secret_key.get_secret_value(), algorithm="HS256")
    with pytest.raises(NonAuthentifie):
        decoder_jeton(jeton, SETTINGS)
