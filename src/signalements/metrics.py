"""Métriques Prometheus exposées sur ``/metrics``."""

from __future__ import annotations

from prometheus_client import Counter, Histogram

HTTP_REQUETES = Counter(
    "http_requests_total",
    "Nombre de requêtes HTTP traitées.",
    ["method", "route", "status"],
)
HTTP_DUREE = Histogram(
    "http_request_duration_seconds",
    "Durée de traitement des requêtes HTTP.",
    ["method", "route"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
)
SIGNALEMENTS_CREES = Counter(
    "signalements_crees_total",
    "Nombre de signalements créés.",
    ["categorie"],
)
TRANSITIONS_STATUT = Counter(
    "signalements_transitions_total",
    "Nombre de changements de statut appliqués.",
    ["de", "vers"],
)
CONNEXIONS = Counter(
    "connexions_total",
    "Tentatives de connexion, par résultat.",
    ["resultat"],
)
