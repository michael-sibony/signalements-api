"""Hachage des mots de passe (Argon2id) et jetons d'accès JWT."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from signalements.config import Settings
from signalements.domain import Role
from signalements.errors import NonAuthentifie

_hacheur = PasswordHasher()
# Empreinte de référence : permet de répondre en temps constant quand l'email est inconnu.
_EMPREINTE_FACTICE = _hacheur.hash("mot-de-passe-factice-pour-temps-constant")


def hacher_mot_de_passe(mot_de_passe: str) -> str:
    return _hacheur.hash(mot_de_passe)


def verifier_mot_de_passe(mot_de_passe: str, empreinte: str) -> bool:
    try:
        return _hacheur.verify(empreinte, mot_de_passe)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def simuler_verification(mot_de_passe: str) -> None:
    """Consomme le même temps qu'une vérification réelle (évite l'énumération des comptes)."""
    verifier_mot_de_passe(mot_de_passe, _EMPREINTE_FACTICE)


def doit_rehacher(empreinte: str) -> bool:
    """Vrai si l'empreinte a été produite avec des paramètres Argon2 plus faibles qu'aujourd'hui."""
    return _hacheur.check_needs_rehash(empreinte)


@dataclass(frozen=True, slots=True)
class JetonDecode:
    sujet: UUID
    role: Role
    expire_le: datetime


def creer_jeton(
    sujet: UUID, role: Role, settings: Settings, *, instant: datetime | None = None
) -> tuple[str, int]:
    """Retourne le jeton signé et sa durée de validité en secondes."""
    emis_le = instant or datetime.now(UTC)
    duree = timedelta(minutes=settings.access_token_expire_minutes)
    charge = {
        "sub": str(sujet),
        "role": role.value,
        "iss": settings.jwt_issuer,
        "iat": emis_le,
        "exp": emis_le + duree,
        "jti": uuid4().hex,
    }
    jeton = jwt.encode(
        charge, settings.jwt_secret_key.get_secret_value(), algorithm=settings.jwt_algorithm
    )
    return jeton, int(duree.total_seconds())


def decoder_jeton(jeton: str, settings: Settings) -> JetonDecode:
    """Vérifie la signature, l'émetteur et l'expiration du jeton."""
    try:
        charge = jwt.decode(
            jeton,
            settings.jwt_secret_key.get_secret_value(),
            algorithms=[settings.jwt_algorithm],
            issuer=settings.jwt_issuer,
            options={"require": ["exp", "iat", "iss", "sub"]},
        )
        return JetonDecode(
            sujet=UUID(charge["sub"]),
            role=Role(charge["role"]),
            expire_le=datetime.fromtimestamp(charge["exp"], UTC),
        )
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        msg = "Jeton d'accès invalide ou expiré"
        raise NonAuthentifie(msg) from exc
