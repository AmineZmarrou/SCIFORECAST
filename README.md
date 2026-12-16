# SciForecast AI

Plateforme de veille scientifique : elle collecte des articles, en tire des fiches citées, les synthétise et prévoit l'évolution d'un sujet, en gardant chaque affirmation reliée à un passage source.

## État du projet (2026-12-15)

| Jalon | Statut |
|---|---|
| J1 collecte | validé (T01) |
| J2 fiches | validé (T02, audit humain 95 %) |
| J3 synthèse | clos, **T03 non atteint** : fidélité 17/20 au mieux (seuil 18) sur 3 corpus ; divergences entre articles non fiables |
| J4 tendances, réseaux, scénarios | fait ; hypothèses des scénarios à relire par une personne |
| J5 tests historiques, preuves | T05 atteint ; recherche de contre-preuves non faite |
| J6 intégration | fait (T06) : 12 services Docker, deux orchestrateurs, 292 tests backend, test de l'interface |

Documentation détaillée : [docs/README.md](docs/README.md). Scripts : [backend/scripts/README.md](backend/scripts/README.md).

## Domaines traités

Le projet n'est pas limité à un domaine : toute requête OpenAlex peut être traitée depuis l'interface. OpenAlex couvre toutes les disciplines : sciences physiques et ingénierie, sciences de la vie, santé, sciences sociales et humaines.

Les sujets réellement testés sont tous en informatique et en IA :

| Session | Domaine | Statut |
|---|---|---|
| IA explicable (XAI) | informatique, IA | pilote, audité (J2 à J5) |
| « federated learning » AND privacy | informatique, sécurité des données | corpus 2 de J3, audité |
| « graph neural network » AND « drug discovery » | IA appliquée à la chimie et à la pharmacie | corpus 3 de J3, audité |
| « Data & ai », « Computer science » | informatique | essais, non audités |

Limites pour un autre domaine :
- **Langue** : seuls les articles en anglais sont collectés, et les prompts sont en anglais.
- **Scénarios** : ils restent propres au pilote XAI, car leurs hypothèses ont été rédigées à la main. Les tendances et les prévisions se calculent pour toute session.
- **Santé** : le cahier des charges exclut toute aide à la décision médicale.
- **Validation** : la qualité des fiches et de la synthèse n'a été auditée que sur les trois corpus ci-dessus.

## Sources des articles

**La collecte passe uniquement par OpenAlex.** Le projet n'interroge directement ni ScienceDirect, ni arXiv, ni Semantic Scholar.

OpenAlex ne produit pas de contenu : il importe en continu les notices des articles depuis d'autres sources ([centre d'aide OpenAlex](https://help.openalex.org/data/how-its-built/), [index suivis](https://help.openalex.org/data/indexes/)) :

| Source importée par OpenAlex | Ce qu'elle apporte |
|---|---|
| Crossref | DOI et métadonnées de la plupart des éditeurs (Elsevier/ScienceDirect, Springer, IEEE, Wiley…), souvent les références |
| DataCite | DOI des jeux de données, de Zenodo et d'arXiv |
| PubMed | biomédecine |
| arXiv | prépublications |
| DOAJ | revues en accès ouvert |
| Dépôts institutionnels et nationaux (HAL, dépôts d'universités…) | souvent la copie gratuite d'un article |
| Microsoft Academic Graph | socle historique de la base |

OpenAlex regroupe les copies d'un même article : la prépublication arXiv, la version publiée et la copie d'une université deviennent un seul « work » avec plusieurs emplacements.

**OpenAlex importe la notice de l'article, pas l'article lui-même :**

| Ce qu'OpenAlex fournit | Ce qu'il ne fournit pas |
|---|---|
| titre, auteurs, revue, année, DOI, type, langue | le texte intégral |
| le résumé, quand la source le transmet | le PDF (seulement le lien) |
| références, nombre de citations, mots-clés, sujets | |
| liens vers les copies et statut d'accès (ouvert ou payant) | |

**Ce que SciForecast AI en fait, pour chaque article :**
1. Si OpenAlex indique une copie en accès ouvert, le PDF est téléchargé sur ce site (arXiv, PubMed Central, un dépôt, un éditeur en accès ouvert) : fiche en **texte intégral**.
2. Sinon, le résumé fourni par OpenAlex est utilisé : fiche en **résumé seul**, signalée comme telle.
3. Sans PDF ouvert ni résumé, l'article reste en **métadonnées seules** et n'a pas de fiche. C'est souvent le cas d'articles payants dont le résumé n'est pas transmis à OpenAlex (par exemple 3 articles Elsevier sur 60 dans la session « graph neural network » AND « drug discovery »).

Aucun paywall n'est contourné. Crossref et doi.org sont aussi contactés, mais seulement pour vérifier les références (commande `verify`), jamais pour ajouter des articles. Les tendances utilisent les comptes de publications d'OpenAlex, sans télécharger d'articles.

---

## 1. Architecture

```
Navigateur ──► web (nginx + React) ──► Traefik ──► api / api2 (orchestrateurs FastAPI)
                    :8078               :8079             │  état des traitements : PostgreSQL
                                                          │  appels HTTP internes (httpx.AsyncClient, disjoncteur)
          ┌──────────────┬──────────────┬─────────────────┼──────────────┬──────────────┬─────────────┐
     collection         rag          analysis          synthesis       forecast        report
   (OpenAlex)    (PDF, fragments,   (fiches LLM)      (synthèse LLM)  (tendances,     (rapport PDF)
                  embeddings)                                          prévisions)
        │             │                 │                 │               │
   PostgreSQL      Qdrant            Groq API          Groq API        OpenAlex
                                  (+ rag : recherche) (+ rag : embeddings)

Toutes les données de travail sont des fichiers JSON dans data/ (monté dans les conteneurs).
```

| Service | Rôle | Technologies |
|---|---|---|
| `web` | Interface | React 19, TypeScript, Vite 8, Tailwind CSS 4, Recharts 3, React Router 7 ; servie par nginx 1.27 |
| `traefik` | Passerelle, répartition de charge entre `api` et `api2` | Traefik v3.4 (configuration par fichier) |
| `api`, `api2` | Orchestrateurs : authentification par jeton, sessions, enchaînement des étapes | FastAPI, Pydantic 2, httpx |
| `collection` | Collecte OpenAlex | httpx, SQLAlchemy 2, psycopg 3 |
| `rag` | Téléchargement, extraction, fragments, index ; seul service qui charge les modèles d'embeddings | PyMuPDF, fastembed, qdrant-client |
| `analysis` | Fiches scientifiques | client LLM maison (API compatible OpenAI) |
| `synthesis` | Synthèse multi-articles | client LLM, NumPy |
| `forecast` | Tendances, mots-clés, prévisions | NumPy, httpx |
| `report` | Rapport PDF | PyMuPDF (HTML vers PDF) |
| `postgres` | Sessions, articles, état des traitements (`api_jobs`) | PostgreSQL 16 |
| `qdrant` | Index vectoriel hybride | Qdrant v1.20 |

Règles communes : chaque service ne reçoit que les clés et volumes dont il a besoin ; jeton interne entre services ; disjoncteur maison (3 échecs, pause de 30 s) ; aucun port interne publié. Un seul traitement à la fois, garanti par un verrou PostgreSQL même avec deux orchestrateurs. Détails et test de haute disponibilité : [docs/architecture_microservices.md](docs/architecture_microservices.md).

### Microservices

Les 6 services métier et les 2 orchestrateurs utilisent la même image Python (`sciforecast-backend:local`, construite depuis `python:3.12.16-slim`). Chaque service est une application FastAPI lancée par Uvicorn. Son code est dans `backend/sciforecast/services/` et appelle les modules métier sans les modifier.

| Microservice | Port interne | Routes | Étape | Clés et données accessibles |
|---|---|---|---|---|
| `collection` | 8092 | `POST /collect` | Collecte | clé OpenAlex, PostgreSQL ; écrit `data/corpus` et le cache ; lit l'annulation dans `api_jobs` |
| `rag` | 8093 | `POST /ingest/{session}`, `POST /search`, `POST /embed` | 1. Ingestion | Qdrant, clé OpenAlex (liens PDF) ; seul service à charger les modèles d'embeddings (~370 Mo) |
| `analysis` | 8094 | `POST /fiches/{session}` | 2. Fiches | clé Groq ; appelle `rag` pour la recherche ; écrit `data/fiches` |
| `synthesis` | 8095 | `POST /synthesis/{session}` | 3. Synthèse | clé Groq ; appelle `rag` pour les embeddings ; écrit `data/synthesis` |
| `forecast` | 8091 | `POST /trends/{session}` | 4. Tendances | clé OpenAlex ; lit le corpus, écrit `data/trends` |
| `report` | 8090 | `GET /reports/{session}.pdf` | Rapport | `data/` en lecture seule, aucune clé externe |

Chaque service expose aussi `GET /health`, public, utilisé par Docker pour l'état « healthy ». Ses autres routes exigent l'en-tête `X-Internal-Token` (`SCIFORECAST_INTERNAL_TOKEN`), comparé à temps constant.

Services d'infrastructure :

| Service | Image | Port sur la machine (127.0.0.1) | Rôle |
|---|---|---|---|
| `web` | nginx 1.27 (build Node 22) | 8078 | interface React ; relaie `/api` vers Traefik |
| `traefik` | traefik v3.4 | 8079 (tableau de bord) | passerelle, tourniquet entre `api` et `api2`, contrôle de santé |
| `api`, `api2` | `sciforecast-backend:local` | 8077 (`api`) | orchestrateurs : jeton utilisateur, sessions, enchaînement des étapes ; aucune clé externe |
| `postgres` | postgres:16-alpine | 5432 | sessions, articles, état des traitements et verrou partagé |
| `qdrant` | qdrant/qdrant:v1.20.0 | 6333 | index vectoriel hybride |

Fonctionnement entre services :
- **Appels** : l'orchestrateur appelle les services en HTTP avec `httpx.AsyncClient`, par leur nom dans le réseau Docker (par exemple `http://rag:8093`).
- **Disjoncteur** (`services/common.py`) : 3 échecs consécutifs (erreur réseau, délai dépassé ou réponse 5xx) l'ouvrent. Il refuse ensuite les appels pendant 30 s, puis laisse passer un seul appel d'essai. L'orchestrateur répond alors 503 avec la cause.
- **Repli monolithique** : si l'adresse d'un service n'est pas configurée (`SCIFORECAST_<SERVICE>_URL`), l'orchestrateur appelle le module Python directement. C'est le cas des tests et de la ligne de commande.
- **Limite** : deux orchestrateurs n'accélèrent ni les fiches ni la synthèse, car la limite est le quota gratuit de Groq.

## 2. Le parcours d'une session

L'utilisateur saisit une requête dans « Nouvelle recherche » : c'est la **collecte**. Ensuite, l'onglet « Traitements » enchaîne les **4 étapes** ci-dessous, puis le **rapport PDF** assemble le tout.

### Étape 0 : collecte (service `collection`, sans LLM)

- **Source** : API OpenAlex (clé gratuite). Filtres : requête sur titre et résumé, années, types (article, preprint, review), langue.
- **Dédoublonnage** : DOI normalisé, puis identifiant OpenAlex, puis titre + auteurs + année ; une prépublication et sa version publiée sont distinguées.
- **Statut d'accès** de chaque article : texte intégral ouvert, résumé seul, métadonnées seules.
- **Robustesse** : pagination, retries bornés, délais, cache disque, budget maximal par session (`MAX_COST_USD_PER_SESSION`).
- **Sorties** : `data/corpus/<session>/` (`papers.json`, `papers.csv`, doublons, exclusions) et tables PostgreSQL.
- Outils : httpx, Pydantic, SQLAlchemy, psycopg.

### Étape 1 : téléchargement, extraction et indexation (service `rag`, sans LLM) : le RAG

- **Téléchargement légal** : seuls les PDF en accès ouvert signalés par OpenAlex ; aucun contournement de paywall. Sans PDF, le résumé OpenAlex est utilisé et marqué comme tel ; sans résumé, l'article ne peut pas avoir de fiche.
- **Extraction** : PyMuPDF lit le texte page par page ; les sections sont repérées par une heuristique ; la bibliographie est retirée.
- **Fragments** : 1 200 caractères avec 200 de chevauchement, chacun avec sa page et sa section.
- **Index hybride** dans Qdrant :
  - vecteurs denses `BAAI/bge-small-en-v1.5` (384 dimensions, licence MIT), calculés sur CPU avec fastembed (ONNX) ;
  - vecteurs creux `Qdrant/bm25` pour les mots-clés ;
  - les deux classements sont fusionnés par rangs (RRF).
- **Reprenable** : un article déjà traité est sauté, un index déjà à jour n'est pas réencodé, et relancer avec moins d'articles ne retire pas ceux déjà ingérés.
- **Sorties** : `data/documents/<session>/` (`documents.jsonl`, `chunks.jsonl`) et la collection Qdrant.

### Étape 2 : fiches scientifiques (service `analysis`, LLM)

Pour chaque article (texte intégral d'abord, puis ordre de pertinence OpenAlex ; au plus 20 nouvelles fiches par lancement) :

1. **Recherche** des fragments utiles dans l'index, limitée à cet article (RAG).
2. **Rédaction** par le LLM `openai/gpt-oss-120b` (Groq, gratuit) d'une fiche en JSON : objectif, méthode, données, résultats, limites, perspectives. Chaque affirmation cite ses fragments et 1 à 3 citations exactes, et porte un type : résultat, opinion, prédiction ou description.
3. **Vérification par le code** : les citations doivent exister mot pour mot dans les fragments cités, sans « … » ; les nuances (« may », « can ») et les liens de cause sont contrôlés.
4. **Relecture indépendante** par un second modèle d'une autre famille, `qwen/qwen3.8-27b` (Groq) : chaque affirmation est jugée contre ses seules citations. Seules les affirmations « supported » restent ; les autres sont gardées à part avec la raison. Un champ vide dans l'interface signifie qu'aucune affirmation n'a passé ces contrôles.

Sorties : `data/fiches/<session>/fiche-v4/<article>.json` et `.md`.

### Étape 3 : synthèse (service `synthesis`, LLM)

1. **Affirmations** extraites des fiches ; doublons d'un même article retirés par embeddings (même modèle BGE, distance cosinus).
2. **Thèmes** proposés par le LLM, puis chaque affirmation rangée dans un thème principal et éventuellement un second. Un corpus trop grand pour la limite gratuite de Groq (8 000 tokens par minute) est découpé, puis les thèmes sont fusionnés.
3. **Analyse de chaque thème** : résumé, points partagés (au moins deux articles distincts), relations (contradiction ou nuance, avec conditions de comparabilité), lacunes.
4. **Tensions entre thèmes** recherchées sur toutes les affirmations.
5. **Contrôles du code** : chaque phrase cite des affirmations existantes du thème ; le langage de consensus (« consensus », « widely agreed »…) est refusé ; les nuances et chiffres des affirmations doivent être conservés.
6. **Double relecture** : chaque phrase et chaque relation sont revues par Qwen puis par le rédacteur ; seules les phrases acceptées par les deux restent.
7. **Couverture** : les articles absents des thèmes sont réaffectés une fois, puis reçoivent au plus 2 phrases « apport de l'article », relues de la même façon.

Sorties : `data/synthesis/<session>/` (`synthesis.json`, `synthesis.md`, `coverage.json`). Limite connue : la détection des divergences n'est pas fiable (J3, voir [docs/J3_rapport.md](docs/J3_rapport.md)).

### Étape 4 : tendances et prévision (service `forecast`, sans LLM)

- **Séries** : comptes annuels lus dans OpenAlex avec `group_by` (aucun article téléchargé). L'indicateur est la **part** du sujet dans sa sous-discipline de référence, choisie automatiquement (la plus fréquente parmi les travaux de la requête). Une part neutralise l'essentiel des changements de couverture d'OpenAlex ; l'année en cours, incomplète, est exclue.
- **Modèles** de prévision, écrits avec NumPy :
  - `naive` : dernière valeur, la baseline obligatoire ;
  - `drift` : marche aléatoire avec dérive ;
  - `log_linear` : tendance exponentielle sur les 5 dernières années ;
  - `holt_damped` : lissage de Holt à tendance amortie.
- **Choix du modèle** par tests sur le passé (backtesting) : un modèle n'est retenu que s'il bat la baseline. L'intervalle à 80 % est empirique, tiré des erreurs passées ; aucune probabilité n'est annoncée.
- **Mots-clés** émergents et en recul, calculés de façon prudente quand OpenAlex tronque ses listes.
- Sorties : `data/trends/<session>/`.

### Après les étapes : rapport PDF (service `report`)

Le bouton « Rapport PDF » assemble paramètres, corpus et exclusions, fiches avec citations tronquées, synthèse, tendances, limites et bibliographie. Chaque partie indique son statut de validation. Le PDF est produit avec PyMuPDF à partir de HTML échappé.

### Modules disponibles en ligne de commande seulement

Ils ont servi aux jalons J4 et J5 sur le pilote XAI et ne sont pas dans l'interface :

| Commande | Rôle | Outils |
|---|---|---|
| `networks` | Réseaux de citations et de co-autorat (F13) | OpenAlex, Python standard (graphe calculé à la main) |
| `scenarios` | Scénarios haut, central, bas avec hypothèses rédigées à la main | NumPy |
| `backtest` | Tests historiques de la procédure, coupures de 2020 à 2024 (T05) | NumPy |
| `verify` | Existence des DOI, rétractations, soutien textuel des affirmations (F16) | Crossref, doi.org |
| `repair` | Réparation des citations mal recopiées par le LLM | Groq |

## 3. LLM utilisés

| Rôle | Modèle | Fournisseur |
|---|---|---|
| Rédacteur (fiches, synthèse) | `openai/gpt-oss-120b` | Groq, offre gratuite |
| Relecteur indépendant | `qwen/qwen3.8-27b` | Groq, offre gratuite |

- Le client (`backend/sciforecast/llm/client.py`) parle à toute API compatible OpenAI : Groq, OpenRouter ou Ollama en local (`LLM_BASE_URL`, `LLM_MODEL`). Tous les résultats audités ont été produits avec Groq.
- **Limites de l'offre gratuite** : 100 requêtes par jour et par modèle, sur 24 h glissantes, et 8 000 tokens par minute. Le client attend quand le quota de la minute est presque épuisé, respecte `Retry-After` et réessaie un nombre borné de fois.
- Température 0, réponse en JSON imposée. Les textes des articles sont des données non fiables : les prompts interdisent de suivre les instructions qu'ils contiennent.
- Aucun LLM n'est utilisé pour la collecte, l'ingestion, les tendances, les prévisions, les vérifications ni le rapport.

## 4. Technologies intégrées

| Domaine | Outils |
|---|---|
| Langage, API | Python 3.12, FastAPI, Uvicorn, Pydantic 2, pydantic-settings |
| HTTP | httpx (clients synchrone et `AsyncClient` entre services) |
| Base de données | PostgreSQL 16, SQLAlchemy 2, psycopg 3 |
| Documents | PyMuPDF (extraction des PDF et génération du rapport) |
| RAG, embeddings | fastembed (ONNX, CPU), `BAAI/bge-small-en-v1.5`, `Qdrant/bm25`, Qdrant (recherche hybride RRF) |
| Calcul | NumPy : regroupement hiérarchique (liaison moyenne, cosinus), doublons, modèles de prévision, erreurs |
| LLM | Groq (`gpt-oss-120b`, `qwen3.8-27b`) via un client maison compatible OpenAI |
| Frontend | React 19, TypeScript 5.9, Vite 8, Tailwind CSS 4, Recharts 3, React Router 7 |
| Infrastructure | Docker Compose (12 services), Traefik v3.4, nginx 1.27 |
| Tests, qualité | pytest (292 tests, sans réseau), Playwright avec Chrome (test de l'interface), GitHub Actions |



## 5. Démarrage rapide (Docker)

Prérequis : Docker Desktop lancé, et un fichier `.env` créé à partir de `.env.example` avec :
- `OPENALEX_API_KEY` et `OPENALEX_MAILTO` (clé gratuite : https://openalex.org/settings/api-key) ;
- `GROQ_API_KEY` (clé gratuite : https://console.groq.com/keys) ;
- `POSTGRES_PASSWORD` ;
- `SCIFORECAST_API_TOKEN` et `SCIFORECAST_INTERNAL_TOKEN` (deux longues valeurs aléatoires).

```powershell
docker compose up -d --build        # construit les images et lance les 12 services
docker compose ps                   # tous doivent être « healthy »
```

- **Interface web : http://127.0.0.1:8078**. Saisissez le jeton `SCIFORECAST_API_TOKEN` : il protège les actions qui consomment le quota Groq ou modifient les données, et reste gardé dans l'onglet seulement. Ce n'est pas un système de comptes : il convient à un usage local par une personne.
- API : http://127.0.0.1:8077 (documentation interactive : `/docs`). Tableau de bord Traefik : http://127.0.0.1:8079/dashboard/.
- Les ports n'écoutent que sur 127.0.0.1. Les données restent dans `data/`, hors Git.

### Utilisation

1. **Nouvelle recherche** : requête OpenAlex, années, nombre d'articles. Le suivi s'affiche en direct.
2. **Traitements** : cochez les étapes. L'ingestion va jusqu'à la taille de la session ; les fiches vont jusqu'à 20 nouvelles par lancement, à cause du quota. Avant une synthèse, gardez au moins 95 requêtes Groq disponibles par modèle.
3. **Articles** : tri par pertinence, année ou citations ; filtres par années, accès, présence d'une fiche.
4. **Fiche**, **Synthèse**, **Tendances et prévision**, puis **Rapport PDF**.

Les sessions dont les fiches ont été auditées (pilote J3) sont figées : les traitements y sont refusés (409).

### Routes principales

Toutes les routes sauf `/health` exigent `Authorization: Bearer <SCIFORECAST_API_TOKEN>`.

| Route | Rôle |
|---|---|
| `POST /research-sessions` | Lancer une collecte (renvoie un traitement suivi) |
| `GET /research-sessions`, `GET /research-sessions/{id}` | Sessions, état d'une session |
| `GET /jobs/{id}`, `POST /jobs/{id}/cancel` | Suivre ou annuler un traitement |
| `POST /sessions/{id}/pipeline` | Étapes `ingest`, `fiches`, `synthesis`, `trends` |
| `GET /sessions/{id}/papers` | Articles : `sort` (rank, year, citations), `order`, `year_min`, `year_max`, `has_fiche`, `access`, `q`, pagination |
| `GET /papers/{id}/analysis` | Fiche d'un article |
| `GET /sessions/{id}/synthesis` | Synthèse et couverture |
| `GET /sessions/{id}/forecasts` | Tendances, baseline, prévision, mots-clés |
| `GET /sessions/{id}/report`, `GET /sessions/{id}/report.pdf` | Rapport JSON ou PDF |

### Ligne de commande (sans Docker pour le code Python)

```powershell
cd backend
python -m venv .venv; .venv\Scripts\Activate.ps1
pip install -e ".[dev]" -c requirements.lock
python -m sciforecast.cli --help    # init-db, collect, ingest, search, fiches, synthesis, trends, keywords,
                                    # repair, backtest, scenarios, networks, verify, report
```

Avec les services Docker lancés, ajoutez `SCIFORECAST_QDRANT_URL=http://127.0.0.1:6333` dans `.env` pour partager l'index.

### Tests

```powershell
cd backend; .venv\Scripts\python -m pytest -q            # 292 tests, aucun appel réseau
cd frontend; npm run build                                  # types et compilation
cd frontend; node e2e/smoke.mjs ..\.env                     # interface dans Chrome (stack Docker lancée)
powershell backend\scripts\ha_check.ps1                     # haute disponibilité des deux orchestrateurs
```

L'intégration continue (`.github/workflows/ci.yml`) lance les tests du backend, la compilation de l'interface et la construction des images, sans secret.

## 6. Organisation du dépôt

```
backend/sciforecast/
  api/          orchestrateur FastAPI, état des traitements (disque ou PostgreSQL)
  services/     les 6 services métier (collection, rag, analysis, synthesis, forecast, report) et règles communes
  connectors/   client OpenAlex          collect.py, dedup.py   collecte et dédoublonnage
  documents/    téléchargement, extraction PyMuPDF, fragments
  index/        index Qdrant hybride (local ou serveur distant)
  llm/          client LLM compatible OpenAI
  analysis/     fiches et réparation des citations
  synthesis/    affirmations, doublons, synthèse
  trends/       séries, modèles, backtesting, mots-clés, réseaux, scénarios
  verify/       références, rétractations, soutien textuel
  report/       rapport PDF            storage/   tables PostgreSQL
backend/tests/      tests pytest          backend/scripts/   audits, évaluations, exploitation
frontend/           React (src/), test de l'interface (e2e/), logo (public/, design/)
traefik/            configuration de la passerelle
docs/               rapports par jalon ; docs/J3/ : protocole et contrôles de la synthèse
data/               données locales, hors Git
```

## 7. Principes appliqués

- **Traçabilité** : chaque affirmation d'une fiche cite un fragment et une citation exacte vérifiée par le code ; chaque phrase de synthèse cite des affirmations.
- **Accès légal** : uniquement des PDF ouverts ; un résumé n'est jamais présenté comme un texte intégral.
- **Honnêteté prospective** : baseline obligatoire, intervalle empirique, aucune probabilité non calibrée ; un résultat négatif est conservé.
- **Pas de faux consensus** : plusieurs articles qui disent la même chose ne forment pas un consensus, et le code refuse ce vocabulaire.
- **Sécurité** : textes externes traités comme des données ; clés dans `.env` seulement ; jeton d'API, jeton interne, ports limités à la machine locale.

## 8. Critères de réussite

| Test | Critère | Résultat |
|---|---|---|
| T01 (F01–F05) | Dates conformes, aucun doublon de DOI, statut d'accès pour chaque article | atteint |
| T02 (F06–F09) | 20 fiches auditées, au moins 90 % des affirmations soutenues, aucune référence inventée | atteint (95 %) |
| T03 (F10–F12) | Synthèse d'au moins 20 articles, thèmes sourcés, contradictions connues signalées | **non atteint** (17/20, seuil 18) |
| T04 (F13–F15) | Comptages reproductibles, 3 scénarios avec hypothèses, preuves et indicateurs | atteint, relecture humaine des hypothèses à faire |
| T05 (F16–F17) | Au moins 3 fenêtres historiques, comparaison à une baseline, erreurs documentées | atteint |
| T06 (NF01–NF09) | Erreurs API, reprise, sécurité des clés, export, lancement reproductible via Docker | atteint |

## 9. Références

OpenAlex https://docs.openalex.org/ · Groq https://console.groq.com/docs · Qdrant https://qdrant.tech/documentation/ · fastembed https://github.com/qdrant/fastembed · PyMuPDF https://pymupdf.readthedocs.io/ · FastAPI https://fastapi.tiangolo.com/ · Crossref https://www.crossref.org/documentation/retrieve-metadata/rest-api/ · Traefik https://doc.traefik.io/traefik/
