# API Signalements

[![CI](https://github.com/michael-sibony/signalements-api/actions/workflows/ci.yml/badge.svg)](https://github.com/michael-sibony/signalements-api/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.12%20%7C%203.13%20%7C%203.14-3776AB)](pyproject.toml)
[![Image Docker](https://img.shields.io/badge/image-ghcr.io-2496ED)](https://github.com/michael-sibony/signalements-api/pkgs/container/signalements-api)
[![Licence MIT](https://img.shields.io/badge/licence-MIT-green)](LICENSE)

API REST de gestion des signalements d'incidents sur la voie publique (nid-de-poule, éclairage
en panne, dépôt sauvage, panneau abîmé...). Les agents créent et traitent les signalements, les
administrateurs affectent, rejettent et clôturent. Chaque action est historisée.

## Ce que fait l'API

- **Signalements** : création, consultation, modification, recherche textuelle (titre,
  description, adresse), filtres (statut, catégorie, priorité, agent affecté, période de
  création), tri (date, priorité) et pagination.
- **Cycle de vie contrôlé** : transitions de statut validées par une machine à états, avec des
  droits différents selon le rôle et un motif obligatoire en cas de rejet.
- **Affectation** : un agent qui démarre le traitement d'un signalement libre le prend en charge
  automatiquement ; un administrateur peut affecter ou réaffecter.
- **Pièces jointes** : enregistrement des métadonnées (nom, type MIME, taille, empreinte SHA-256,
  clé de stockage) avec contrôles (types autorisés, 10 Mio maximum, doublons, 20 fichiers par
  signalement).
- **Historique** : création, modification, changement de statut, affectation et ajout de pièce
  jointe sont journalisés avec leur auteur et leur horodatage.
- **Comptes et rôles** : `agent` et `administrateur`, authentification JWT, mots de passe Argon2id.
- **Exploitation** : journaux JSON avec identifiant de requête, `/health`, `/health/live`,
  `/metrics` (Prometheus), erreurs au format `application/problem+json` (RFC 9457).

### Cycle de vie d'un signalement

```mermaid
stateDiagram-v2
    [*] --> nouveau
    nouveau --> en_cours : prise en charge par un agent
    nouveau --> rejete : administrateur, motif obligatoire
    en_cours --> resolu : agent affecté
    en_cours --> rejete : administrateur, motif obligatoire
    resolu --> clos : administrateur
    resolu --> en_cours : réouverture
    rejete --> nouveau : administrateur
    clos --> [*]
```

Un signalement `rejete` ou `clos` est figé : son contenu, son affectation et ses pièces jointes ne
peuvent plus changer.

## Démarrage rapide

### Avec Docker Compose (API + PostgreSQL)

```bash
docker compose up --build -d

# Premier compte administrateur
docker compose run --rm -e SIGNALEMENTS_MOT_DE_PASSE='Choisir-un-mot-de-passe-solide' api \
  signalements-cli creer-utilisateur --email admin@example.org --nom "Administrateur"
```

L'API écoute sur <http://localhost:8000> et la documentation OpenAPI interactive est sur
<http://localhost:8000/docs>. Les migrations Alembic sont appliquées par le service
`migrations` avant le démarrage de l'API.

### En local (Python 3.12 ou plus)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env            # puis ajuster DATABASE_URL et JWT_SECRET_KEY
alembic upgrade head
uvicorn signalements.main:create_app --factory --reload
```

Image publiée : `docker pull ghcr.io/michael-sibony/signalements-api:latest`

## Exemples de requêtes

```bash
API=http://localhost:8000/api/v1

# Connexion : récupère un jeton JWT
TOKEN=$(curl -s -X POST $API/auth/connexion -H 'Content-Type: application/json' \
  -d '{"email": "admin@example.org", "mot_de_passe": "Choisir-un-mot-de-passe-solide"}' \
  | jq -r .access_token)
AUTH="Authorization: Bearer $TOKEN"

# Créer un signalement
curl -s -X POST $API/signalements -H "$AUTH" -H 'Content-Type: application/json' -d '{
  "titre": "Lampadaire éteint",
  "description": "Le lampadaire face au numéro 3 ne s’allume plus depuis lundi.",
  "categorie": "eclairage",
  "priorite": "haute",
  "adresse": "3 place du Marché",
  "latitude": 45.7578,
  "longitude": 4.8320
}'

# Rechercher : statuts multiples, texte, tri par priorité décroissante, pagination
curl -s "$API/signalements?statut=nouveau&statut=en_cours&q=lampadaire&tri=-priorite&page=1&taille=20" \
  -H "$AUTH"

# Affecter un agent, puis changer le statut
curl -s -X PUT $API/signalements/$ID/affectation -H "$AUTH" -H 'Content-Type: application/json' \
  -d "{\"agent_id\": \"$AGENT_ID\"}"
curl -s -X POST $API/signalements/$ID/statut -H "$AUTH" -H 'Content-Type: application/json' \
  -d '{"statut": "rejete", "commentaire": "Doublon du signalement précédent"}'

# Déclarer une pièce jointe déjà déposée dans le stockage objet
curl -s -X POST $API/signalements/$ID/pieces-jointes -H "$AUTH" -H 'Content-Type: application/json' -d '{
  "nom_fichier": "photo.jpg", "type_mime": "image/jpeg", "taille_octets": 245760,
  "empreinte_sha256": "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
  "cle_stockage": "signalements/2026/12/photo.jpg"
}'

# Historique complet
curl -s $API/signalements/$ID/historique -H "$AUTH"
```

Réponse paginée :

```json
{
  "elements": [{ "id": "6f1c...", "titre": "Lampadaire éteint", "statut": "nouveau", "priorite": "haute", "...": "..." }],
  "total": 42,
  "page": 1,
  "taille": 20,
  "pages": 3
}
```

Erreur (toujours au format `application/problem+json`, avec un `code` stable) :

```json
{
  "type": "about:blank",
  "title": "Transition de statut invalide",
  "status": 409,
  "detail": "Passage du statut « clos » au statut « en_cours » impossible",
  "code": "transition_invalide"
}
```

## Points d'entrée

| Méthode | Chemin | Rôle | Description |
|---|---|---|---|
| POST | `/api/v1/auth/connexion` | public | Obtenir un jeton d'accès |
| GET | `/api/v1/auth/moi` | connecté | Profil courant |
| POST | `/api/v1/signalements` | connecté | Créer un signalement |
| GET | `/api/v1/signalements` | connecté | Rechercher (filtres, tri, pagination) |
| GET | `/api/v1/signalements/{id}` | connecté | Détail et transitions possibles |
| PATCH | `/api/v1/signalements/{id}` | auteur, agent affecté, admin | Modifier le contenu |
| POST | `/api/v1/signalements/{id}/statut` | agent affecté, admin | Changer le statut |
| PUT | `/api/v1/signalements/{id}/affectation` | admin | Affecter ou retirer un agent |
| GET | `/api/v1/signalements/{id}/historique` | connecté | Historique des événements |
| POST, GET | `/api/v1/signalements/{id}/pieces-jointes` | auteur, agent affecté, admin | Pièces jointes |
| POST, GET, PATCH | `/api/v1/utilisateurs` | admin | Gestion des comptes |
| GET | `/health`, `/health/live` | public | Santé (avec et sans base de données) |
| GET | `/metrics` | public | Métriques Prometheus |

## Configuration

Toutes les options sont lues dans les variables d'environnement (ou un fichier `.env`).

| Variable | Défaut | Rôle |
|---|---|---|
| `ENVIRONMENT` | `development` | `development`, `test` ou `production` |
| `DATABASE_URL` | PostgreSQL local | URL SQLAlchemy (`postgresql+psycopg://...`) |
| `JWT_SECRET_KEY` | valeur de développement | Clé de signature, 32 caractères minimum, **obligatoire en production** |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `60` | Durée de validité des jetons |
| `LOG_LEVEL` / `LOG_JSON` | `INFO` / `true` | Niveau et format des journaux |
| `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` | `5` / `10` | Pool de connexions |

Au démarrage en `production`, l'application refuse de se lancer si la clé JWT est absente ou
trop courte.

## Tests et qualité

```bash
pytest --cov                     # base SQLite en mémoire, sans dépendance externe
TEST_DATABASE_URL=postgresql+psycopg://user:motdepasse@localhost:5432/test pytest --cov
ruff check . && ruff format --check . && mypy
```

- **Tests unitaires** (`tests/unit`) : machine à états, sécurité (Argon2, JWT expiré, mauvaise
  clé, `alg=none`), validation des schémas, configuration, journaux JSON.
- **Tests d'intégration** (`tests/integration`) : toutes les routes via HTTP, contre PostgreSQL
  en CI (schéma créé par les migrations Alembic). Un test vérifie l'aller-retour
  `downgrade`/`upgrade` et l'absence d'écart entre modèles et migrations (`alembic check`).
- Couverture minimale exigée : 80 % (environ 98 % actuellement).
- `mypy --strict` sur tout le package, `ruff` avec les règles de sécurité (`S`), de bugs (`B`) et
  de complexité (`PL`).

## CI/CD

Workflow GitHub Actions [`ci.yml`](.github/workflows/ci.yml) :

1. **Lint et typage** : ruff (lint + format) et mypy strict.
2. **Tests** sur Python 3.12, 3.13 et 3.14 avec un conteneur PostgreSQL 17 : migrations,
   `alembic check`, tests unitaires et d'intégration, seuil de couverture.
3. **Image Docker** : construction multi-étapes, test de fumée du conteneur (utilisateur non
   root, `/health`, `/metrics`), scan **Trivy** bloquant sur les vulnérabilités critiques ou
   élevées corrigeables (rapport SARIF dans l'onglet Security), puis publication sur
   `ghcr.io/michael-sibony/signalements-api` (tags `latest` et SHA, SBOM et provenance) sur `main`.
4. **CodeQL** sur le code Python et sur les workflows.

Un [`.gitlab-ci.yml`](.gitlab-ci.yml) équivalent (lint, tests PostgreSQL, image sur le registre
du projet, Trivy, SAST) est fourni pour GitLab. Dependabot suit les dépendances Python, l'image
de base et les actions.

## Structure

```text
├── alembic/                    migrations (versions/0001 : schéma initial)
├── src/signalements/
│   ├── main.py                 fabrique de l'application (create_app)
│   ├── config.py               configuration par variables d'environnement
│   ├── domain.py               langage métier et machine à états (sans dépendance)
│   ├── models.py               modèle SQLAlchemy 2
│   ├── schemas.py              schémas Pydantic v2 (entrées/sorties)
│   ├── services/               cas d'utilisation (signalements, utilisateurs)
│   ├── routers/                routes HTTP (auth, signalements, utilisateurs, système)
│   ├── security.py             Argon2id et JWT
│   ├── deps.py                 dépendances FastAPI (session, utilisateur courant, rôles)
│   ├── middleware.py           identifiant de requête, journal d'accès, métriques
│   ├── handlers.py             erreurs au format RFC 9457
│   ├── log.py / metrics.py     journaux JSON et métriques Prometheus
│   └── cli.py                  signalements-cli (création de comptes)
├── tests/unit/                 règles et composants isolés
├── tests/integration/          API + base de données
├── Dockerfile                  image multi-étapes non root
└── docker-compose.yml          API + PostgreSQL + migrations
```

## Choix techniques

- **Couches séparées** : `domain` (règles pures, testées sans base), `services` (cas
  d'utilisation et transactions), `routers` (HTTP uniquement). Le langage métier est en
  français, comme les échanges avec les utilisateurs de l'API ; le vocabulaire technique reste
  en anglais.
- **SQLAlchemy 2 en mode synchrone** : les routes `def` s'exécutent dans le pool de threads de
  FastAPI. C'est simple, éprouvé et sans piège de chargement paresseux en asynchrone.
- **Énumérations en `VARCHAR` + contrainte `CHECK`** plutôt qu'en type `ENUM` PostgreSQL : ajouter
  une valeur ne demande pas de migration de type.
- **Dates toujours en UTC avec fuseau** (type `UTCDateTime`), y compris sous SQLite.
- **Identifiants** : UUID pour les ressources exposées, entier séquentiel pour l'historique (ordre
  d'insertion garanti).
- **Sécurité** : Argon2id avec réhachage automatique, vérification factice en temps constant pour
  les emails inconnus, JWT signé avec `iss`, `exp`, `iat` et `jti`, rôle et statut du compte relus
  en base à chaque requête (une désactivation prend effet immédiatement), recherche `LIKE` avec
  échappement des jokers, noms de fichiers filtrés.
- **Observabilité** : chaque ligne de journal porte le `request_id` (repris de `X-Request-ID` s'il
  est sûr) ; les métriques utilisent le gabarit de route pour garder une cardinalité bornée.
- **Pièces jointes** : l'API gère les métadonnées ; le fichier lui-même est déposé dans un
  stockage objet (S3, MinIO...), par exemple via une URL présignée.
- **Conteneur** : image multi-étapes sans outils de build, utilisateur non root (uid 10001),
  `HEALTHCHECK`, migrations exécutées par un service dédié plutôt qu'au démarrage de l'API.

Pistes d'évolution : limitation de débit (au niveau du reverse proxy ou applicative), jetons de
rafraîchissement, génération d'URL présignées pour le dépôt des fichiers, recherche plein texte
PostgreSQL (`tsvector`) si le volume l'exige.

## Licence

[MIT](LICENSE) © 2026 Michael Sibony

---

### English summary

REST API for managing public-space incident reports (potholes, broken street lights, illegal
dumping...). Built with **FastAPI, SQLAlchemy 2, Alembic, PostgreSQL and Pydantic v2**: JWT
authentication with agent/administrator roles, a validated status workflow, assignment, file
attachment metadata, a full audit trail, search with filters, sorting and pagination. Production
concerns are covered: structured JSON logs with request IDs, `/health` and Prometheus `/metrics`,
RFC 9457 error responses, strict typing (mypy), ruff, unit and PostgreSQL integration tests (98 %
coverage), a non-root multi-stage Docker image, and a GitHub Actions pipeline with Trivy, CodeQL
and image publishing to GHCR (a GitLab CI equivalent is included). Run it with
`docker compose up --build`.
