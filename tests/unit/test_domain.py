from __future__ import annotations

import pytest

from signalements.domain import (
    TRANSITIONS,
    Priorite,
    Role,
    Statut,
    transitions_possibles,
    verifier_transition,
)
from signalements.errors import AccesRefuse, TransitionInvalide

TOUTES_LES_PAIRES = [(a, b) for a in Statut for b in Statut]


@pytest.mark.parametrize(("actuel", "cible"), TOUTES_LES_PAIRES)
def test_un_administrateur_suit_exactement_le_graphe_des_transitions(
    actuel: Statut, cible: Statut
) -> None:
    if cible in TRANSITIONS[actuel]:
        verifier_transition(actuel, cible, Role.ADMINISTRATEUR)
    else:
        with pytest.raises(TransitionInvalide):
            verifier_transition(actuel, cible, Role.ADMINISTRATEUR)


@pytest.mark.parametrize(
    ("actuel", "cible"),
    [
        (Statut.NOUVEAU, Statut.EN_COURS),
        (Statut.EN_COURS, Statut.RESOLU),
        (Statut.RESOLU, Statut.EN_COURS),
    ],
)
def test_un_agent_peut_faire_avancer_le_traitement(actuel: Statut, cible: Statut) -> None:
    verifier_transition(actuel, cible, Role.AGENT)


@pytest.mark.parametrize(
    ("actuel", "cible"),
    [
        (Statut.NOUVEAU, Statut.REJETE),
        (Statut.EN_COURS, Statut.REJETE),
        (Statut.RESOLU, Statut.CLOS),
        (Statut.REJETE, Statut.NOUVEAU),
    ],
)
def test_rejet_cloture_et_reouverture_sont_reserves_aux_administrateurs(
    actuel: Statut, cible: Statut
) -> None:
    with pytest.raises(AccesRefuse):
        verifier_transition(actuel, cible, Role.AGENT)


def test_un_signalement_clos_est_definitif() -> None:
    assert TRANSITIONS[Statut.CLOS] == frozenset()
    assert transitions_possibles(Statut.CLOS, Role.ADMINISTRATEUR) == []


def test_transitions_possibles_dependent_du_role() -> None:
    assert transitions_possibles(Statut.NOUVEAU, Role.AGENT) == [Statut.EN_COURS]
    assert transitions_possibles(Statut.NOUVEAU, Role.ADMINISTRATEUR) == [
        Statut.EN_COURS,
        Statut.REJETE,
    ]
    assert transitions_possibles(Statut.REJETE, Role.AGENT) == []


def test_rang_de_priorite_croissant() -> None:
    rangs = [p.rang for p in (Priorite.BASSE, Priorite.NORMALE, Priorite.HAUTE, Priorite.URGENTE)]
    assert rangs == sorted(rangs)
    assert len(set(rangs)) == len(rangs)
