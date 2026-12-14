# Architecture : passage progressif aux microservices

Cible : Traefik devant deux orchestrateurs FastAPI, qui appellent sept services métier en HTTP (httpx.AsyncClient, DNS Docker, disjoncteur). Chaque étape garde l'application utilisable et testée.

## État

| Étape | État | Détail |
|---|---|---|
| 1. Qdrant en serveur Docker | fait | service `qdrant`, index migré (6 646 fragments), recherches équivalentes à l'index local (`scripts/compare_qdrant.py`) |
| 2. État des traitements partagé | fait | table PostgreSQL `api_jobs`, verrou consultatif « un traitement à la fois », annulation entre instances, battement (« interrupted » après 60 s sans battement) |
| 3. Traefik | fait | nginx → Traefik → orchestrateur ; contrôle de santé ; configuration par fichier (`traefik/dynamic.yml`), sans accès au socket Docker |
| 4. Services métier | fait | 7 services ; l'orchestrateur ne détient plus aucune clé externe (OpenAlex, Groq) |
| 5. Deux orchestrateurs, répartition de charge | fait | `api` et `api2` en tourniquet derrière Traefik ; nouvelle tentative sur l'autre instance si la connexion est refusée ; test : `backend/scripts/ha_check.ps1` (7 contrôles) |

## Services

| Service | Modules | Port interne | Accès | État |
|---|---|---|---|---|
| `api` (orchestrateur) | `api/` | 8077 | routes publiques via Traefik ; jeton utilisateur, base, jeton interne ; aucune clé externe | en place |
| `report` | `report/` | 8090 | `/data` en lecture seule, aucune clé externe | fait |
| `forecast` | `trends/` | 8091 | clé OpenAlex seule ; corpus en lecture seule, écrit `data/trends` | fait |
| `collection` | `collect.py`, `connectors/` | 8092 | clé OpenAlex, PostgreSQL ; écrit `data/corpus` et le cache ; annulation lue dans `api_jobs` | fait |
| `rag` | `documents/`, `index/` | 8093 | Qdrant, clé OpenAlex (liens PDF) ; seul service à charger les modèles (~370 Mo) ; routes `/ingest`, `/search`, `/embed` | fait |
| `analysis` | `analysis/` | 8094 | clé Groq, rag (recherche) ; écrit `data/fiches` | fait |
| `synthesis` | `synthesis/` | 8095 | clé Groq, rag (embeddings) ; écrit `data/synthesis` | fait |

## Règles communes (`sciforecast/services/common.py`)

- **Disjoncteur maison** (aiobreaker n'est plus maintenu depuis 2021) : 3 échecs consécutifs (erreur réseau, délai dépassé ou 5xx) l'ouvrent ; il refuse alors les appels pendant 30 s sans attendre le réseau ; puis un seul appel d'essai. Une réponse 4xx ne compte pas comme un échec. L'orchestrateur répond 503 avec la cause.
- **Authentification interne** : en-tête `X-Internal-Token` (`SCIFORECAST_INTERNAL_TOKEN`), comparé à temps constant.
- **Moindre privilège** : un service ne reçoit que les variables et les volumes dont il a besoin ; aucun port publié sur l'hôte.
- **Repli** : si l'adresse d'un service n'est pas configurée (`SCIFORECAST_<SERVICE>_URL`), l'orchestrateur appelle le module directement (fonctionnement monolithique, tests, ligne de commande).
- **Résultats audités** : les services réutilisent les modules sans les modifier.

## Mémoire mesurée (11 conteneurs, après un traitement complet)

Environ 1,1 Go au total : rag 290 Mo (modèles d'embeddings), analysis 210 Mo, synthesis 120 Mo, api 90 Mo, chacun des autres moins de 100 Mo.

## Test de haute disponibilité (`backend/scripts/ha_check.ps1`, 2026-12-14)

| Contrôle | Résultat |
|---|---|
| Répartition de 20 requêtes | 10 sur `api`, 10 sur `api2` |
| Suivi d'un traitement depuis les deux instances | oui |
| Second traitement refusé, quelle que soit l'instance | 409 sur 4 essais |
| Annulation reçue par l'une ou l'autre instance | traitement « cancelled » |
| Arrêt brutal (`docker compose kill`) de l'instance qui exécute | l'autre répond : 6 réponses 200 sur 6 |
| Traitement de l'instance arrêtée | « interrupted » en 45 s (pas de battement depuis 60 s) |
| Nouveau traitement après l'arrêt | accepté (verrou libéré par PostgreSQL à la fermeture de la connexion) |

Traefik ne relance une requête sur l'autre instance que si la connexion a été refusée, jamais après une réponse : un traitement n'est donc jamais lancé deux fois.

## Limites connues

- Deux orchestrateurs n'accélèrent pas les fiches ni la synthèse : la limite est le quota gratuit de Groq.
- Mémoire : 7,4 Go sur ce poste ; chaque service Python occupe environ 100 à 200 Mo, et seul `rag` doit charger les modèles d'embeddings.
