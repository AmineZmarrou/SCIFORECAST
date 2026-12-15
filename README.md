# SciForecast AI

Plateforme intelligente de recherche scientifique, de fusion des connaissances et de prospective fondée sur les preuves.

> Source : `SciForecast_AI_Cahier_des_charges_v1.pdf` (version 1.0, statut : référence initiale à valider).
> Projet d'ingénierie Data & IA, prototype évolutif développé en 12 semaines. Domaine pilote : l'intelligence artificielle.

## État du projet (2026-12-15)

| Jalon | Statut |
|---|---|
| J1 collecte | validé (T01) |
| J2 fiches | validé (T02, audit humain 95 %) |
| J3 synthèse | clos, **T03 non atteint** : fidélité 17/20 au mieux (seuil 18), divergences entre articles non fiables |
| J4 tendances, réseaux, scénarios | fait ; hypothèses des scénarios à relire par une personne |
| J5 tests historiques, preuves | T05 atteint ; recherche de contre-preuves non faite |
| J6 intégration | fait (T06) : 12 services Docker, deux orchestrateurs, 281 tests |

Index de la documentation : [docs/README.md](docs/README.md). Scripts : [backend/scripts/README.md](backend/scripts/README.md).

## Organisation du dépôt

```
backend/sciforecast/   code Python : api/ (orchestrateur), services/ (7 microservices), collect, connectors,
                       documents, index, analysis, synthesis, trends, verify, report, storage
backend/tests/         tests (pytest, aucun appel réseau)
backend/scripts/       outils d'audit, d'évaluation et d'exploitation
frontend/              interface React (Vite, Tailwind CSS 4) servie par nginx ; e2e/ : test de l'interface
traefik/               passerelle et répartition de charge
docs/                  rapports par jalon ; docs/J3/ : protocole et contrôles de la synthèse
data/                  données locales, hors Git (corpus, fiches, audits, index, rapports PDF)
```

---

## Démarrage rapide (Docker)

Prérequis : Docker Desktop lancé, un fichier `.env` complété à partir de `.env.example` (clés gratuites OpenAlex et Groq, mot de passe PostgreSQL, `SCIFORECAST_API_TOKEN`).

```powershell
docker compose up -d --build        # PostgreSQL + API + interface web
docker compose ps                   # les 12 services doivent être « healthy » (architecture : docs/architecture_microservices.md)
```

- **Interface web : http://127.0.0.1:8078** (saisir le jeton `SCIFORECAST_API_TOKEN` en haut de la page)
- API : http://127.0.0.1:8077 ; documentation interactive : http://127.0.0.1:8077/docs
- Toutes les routes sauf `/health` exigent l'en-tête `Authorization: Bearer <SCIFORECAST_API_TOKEN>`.
- Les services n'écoutent que sur la machine locale (127.0.0.1). Les données restent dans `data/` (monté dans le conteneur).

| Route | Rôle |
|---|---|
| `POST /research-sessions` | Lancer une collecte (traitement long, renvoie un job) |
| `GET /research-sessions`, `GET /research-sessions/{id}` | Lister les sessions, état d'une session et de ses jobs |
| `GET /jobs/{id}`, `POST /jobs/{id}/cancel` | Suivre ou annuler un traitement |
| `GET /sessions/{id}/papers` | Articles retenus (filtre `access`, pagination) |
| `GET /papers/{id}/analysis` | Fiche scientifique d'un article |
| `GET /sessions/{id}/synthesis` | Synthèse et couverture des articles |
| `GET /sessions/{id}/forecasts` | Tendances, comparaison à la baseline, prévision, mots-clés |
| `GET /sessions/{id}/report` | Rapport assemblé (JSON) |
| `GET /sessions/{id}/report.pdf` | Rapport final (PDF) |
| `POST /sessions/{id}/pipeline` | Ingestion, fiches, synthèse (job annulable entre étapes ; sessions auditées figées) |

Exemple :

```powershell
$h = @{ Authorization = "Bearer <jeton>" }
Invoke-RestMethod http://127.0.0.1:8077/research-sessions -Headers $h
```

### Tests

```powershell
cd backend; .venv\Scripts\python -m pytest -q          # tests du backend (aucun appel réseau)
cd frontend; npm run build                                # vérification des types et compilation
cd frontend; node e2e/smoke.mjs ..\.env                   # test de l'interface dans Chrome, stack Docker démarrée
```

L'intégration continue (`.github/workflows/ci.yml`) lance les tests du backend, la compilation de l'interface et la construction des images Docker à chaque envoi sur GitHub. Elle n'utilise aucun secret.

### Interface web (React)

Dans Docker, elle est servie par nginx sur le port 8078, qui relaie `/api` vers Traefik (passerelle et répartition de charge, `traefik/dynamic.yml` ; tableau de bord : http://127.0.0.1:8079/dashboard/), qui relaie vers l'API. Pour la modifier avec rechargement automatique :

```powershell
cd frontend
npm install
npm run dev          # http://127.0.0.1:5173 ; /api est relayé vers l'API (port 8077)
```

Saisissez le jeton `SCIFORECAST_API_TOKEN` en haut de la page ; il est gardé dans l'onglet seulement. Écrans : sessions, nouvelle recherche (avec suivi et annulation), articles, fiche détaillée avec citations, synthèse (thèmes, points partagés, divergences, couverture), tendances et prévision (graphique, comparaison à la baseline, mots-clés). Le bouton « Rapport PDF » télécharge le rapport final de la session.

### Rapport final (PDF)

```powershell
python -m sciforecast.cli report --session <id>   # écrit data/reports/rapport-<id>.pdf
```

Le rapport contient les paramètres et la source interrogée, le corpus et les exclusions, la synthèse, les tendances et la prévision, les limites, les fiches avec leurs citations (tronquées) et la bibliographie. Chaque partie indique son statut de validation (audit humain ou « non auditée ») ; une partie pas encore produite est annoncée comme telle. La table des statuts est `VALIDATION` dans `backend/sciforecast/report/pdf.py`, mise à jour à la main après chaque audit.

L'onglet « Traitements » d'une session lance l'ingestion, les fiches et la synthèse. Les résultats produits ainsi ne sont pas audités. La session pilote et toute session dont les fiches ont été auditées sont figées (refus 409). L'état des traitements est enregistré dans PostgreSQL (table `api_jobs`) quand `SCIFORECAST_DATABASE_URL` est défini, ce qui est le cas dans Docker. Un verrou de la base garantit un seul traitement à la fois même avec plusieurs instances de l'API, et un traitement dont l'instance s'est arrêtée apparaît « interrupted » au bout d'une minute. Sans base, l'état est gardé dans `data/jobs/` (une seule instance). L'étape « Tendances » calcule la part du sujet de la session dans sa discipline de référence, choisie automatiquement (la sous-discipline OpenAlex la plus fréquente parmi les travaux de la requête), puis la prévision et les mots-clés, dans `data/trends/<session>/`. Sans LLM, environ une minute ; résultat non audité. En ligne de commande : `python scripts/session_trends.py <session>`. Les scénarios restent propres au pilote, car leurs hypothèses sont rédigées à la main. L'index de recherche est un serveur Qdrant (service `qdrant`, port 6333 sur 127.0.0.1) partagé par l'API et la ligne de commande (`SCIFORECAST_QDRANT_URL=http://127.0.0.1:6333` dans `.env`). Sans ce réglage, l'index est en mode fichier local (`data/qdrant`, un seul processus à la fois). Copie de l'index local vers le serveur : `python scripts/migrate_qdrant.py http://127.0.0.1:6333`, puis vérification : `python scripts/compare_qdrant.py http://127.0.0.1:6333`. Le sujet étudié est un profil (`--topic`, voir `backend/sciforecast/topics.py`) ; le pilote est la XAI.

## 1. Le problème

La littérature scientifique est volumineuse, dispersée entre plusieurs bases et souvent inaccessible en texte intégral. Pour se faire une vision d'ensemble d'un domaine, il faut rechercher, lire, comparer et interpréter des dizaines d'articles à la main.

**Question centrale :** comment transformer des publications hétérogènes en connaissances structurées, traçables et exploitables, pour formuler des hypothèses sur l'évolution future d'un domaine ?

## 2. Ce que fait SciForecast AI

L'utilisateur saisit un sujet (ex. « agents IA en entreprise ») avec des filtres. Le système :

1. **Recherche** les publications dans plusieurs bases (OpenAlex, Semantic Scholar, Crossref, arXiv...), filtre par période et statut d'accès, et supprime les doublons.
2. **Analyse** chaque article et produit une fiche normalisée : objectif, méthode, résultats, limites, perspectives, avec les passages sources cités.
3. **Fusionne** les connaissances : il regroupe les affirmations par thème et détecte les convergences, contradictions et lacunes. Le résultat est une synthèse transversale, pas une concaténation de résumés.
4. **Analyse les tendances** : nombre de publications par période, thèmes émergents, réseaux de citations.
5. **Prévoit** : prévisions statistiques chiffrées avec intervalle d'incertitude, et scénarios (optimiste, central, pessimiste) avec hypothèses et indicateurs observables.
6. **Vérifie** : existence des références, soutien réel de chaque affirmation par le texte, rétractations, contre-preuves. Le système est aussi testé sur le passé (backtesting).
7. **Restitue** un rapport exportable, explicable et vérifiable, avec la bibliographie originale.

**Public cible :** étudiants, chercheurs, ingénieurs, analystes de veille technologique, équipes d'innovation.

**Positionnement :** des outils comme Elicit, Consensus, SciSpace, ResearchRabbit ou Connected Papers couvrent une partie du besoin. SciForecast AI vise l'intégration complète : recherche, synthèse, analyse temporelle, prospective et validation historique.

## 3. Principes non négociables

- **Traçabilité :** chaque affirmation est reliée à un passage source (article, page ou section, identifiant de fragment). Aucune citation inventée.
- **Accès légal :** pas de contournement de paywall. Un résumé public n'est jamais traité comme un texte intégral. Sans contenu accessible, seules les métadonnées sont conservées.
- **Honnêteté prospective :** pas de probabilité non calibrée. Pas d'extrapolation si l'historique est insuffisant. Si un modèle ne bat pas la baseline, le résultat négatif est conservé.
- **Prudence sur le consensus :** une majorité d'articles ne vaut pas preuve de consensus scientifique.
- **Sécurité IA :** les textes externes sont des données non fiables. Les instructions qu'ils contiennent ne déclenchent jamais d'outils.

## 4. Versions

| Fonction | V1 MVP | V2 avancée | V3 cible |
|---|---|---|---|
| Recherche, filtres, dédoublonnage | Oui | Oui | Oui |
| Résumés cités, RAG, synthèse | Oui | Oui | Oui |
| Tendances, prévision statistique | Non | Oui | Oui |
| Scénarios simples et backtesting | Non | Oui | Oui |
| Orchestration agentique (LangGraph) | Non | Oui | Oui |
| Graphe de connaissances / GraphRAG | Non | Option | Oui |
| Figures, tableaux, RAG multimodal | Non | Option | Oui |
| Scénarios avancés, exploration interactive | Non | Non | Oui |

**Périmètre des 12 semaines :** V1 complète et noyau V2 sur un domaine pilote, avec 20 à 100 articles par session.

**Hors périmètre :** entraîner un LLM de zéro, contourner les paywalls, prédire avec certitude des découvertes ou des décisions médicales, couvrir toutes les disciplines.

## 5. Architecture

```
Utilisateur → Interface web → API FastAPI → Collecte → Extraction / Indexation
           → Analyse (fiches) → Fusion → Tendances / Prévision → Vérification → Rapport
```

| Couche | Responsabilité |
|---|---|
| Interface web | Paramètres, suivi du traitement, résultats, export |
| API FastAPI | Validation, authentification, sessions, endpoints |
| Orchestration | Workflow déterministe en V1, LangGraph en V2 |
| Collecte / traitement | Connecteurs, contrôle d'accès, extraction, indexation |
| Intelligence | RAG, résumés, fusion, tendances, scénarios, vérification |
| Persistance | PostgreSQL, Qdrant (vecteurs), Neo4j en V3 |
| Restitution | Rapport, graphiques, références, journal d'exécution |

En V2/V3, le travail est réparti entre agents spécialisés (Superviseur, Research, Access, Extraction, Analysis, Fusion, Trend, Forecasting, Critic, Report). Les tâches déterministes (filtrage, dédoublonnage, calculs, contrôle d'accès) restent des fonctions Python classiques, pas des appels LLM.

## 6. Stack technique

| Domaine | Choix proposé |
|---|---|
| Langage / API | Python, FastAPI, Pydantic |
| Frontend | Next.js, React, Tailwind CSS (Streamlit possible pour le prototype) |
| LLM / RAG | API LLM configurable ou Ollama, LangChain, LangGraph (V2) |
| Documents / NLP | PyMuPDF, Docling, spaCy, Sentence Transformers / BGE |
| Stockage | PostgreSQL, Qdrant, Neo4j (V3) |
| Analyse / ML | Pandas, NumPy, scikit-learn, BERTopic, statsmodels, Prophet |
| Graphiques | Plotly ou Recharts, NetworkX |
| Jobs / monitoring | Celery, Redis si nécessaire, Langfuse en option |
| Qualité / livraison | Pytest, Docker Compose, GitHub Actions |

**Matériel de départ :** le cahier des charges prévoit un Dell G15 avec GTX 1650 Ti (4 Go VRAM). La machine de développement réelle a 7,4 Go de RAM et un GPU AMD intégré, sans GPU NVIDIA.

**Choix validé : 0 $ de dépense, uniquement du gratuit et de l'open source.** Le LLM tourne en local avec Ollama (licence MIT) et le modèle qwen3:4b (Apache 2.0, 2,5 Go), sur CPU. Aucune API payante.

### Modèle de données minimal

`ResearchSession`, `Paper`, `Document`, `Chunk`, `Claim`, `Evidence`, `Theme`, `Forecast`, `Job`.

### API indicative

```
POST /research-sessions
GET  /research-sessions/{id}
GET  /sessions/{id}/papers
GET  /papers/{id}/analysis
GET  /sessions/{id}/synthesis
GET  /sessions/{id}/forecasts
GET  /sessions/{id}/report
GET  /sessions/{id}/report.pdf
```

## 7. Plan de réalisation (12 semaines)

| Semaines | Jalon | Travaux | Livrable |
|---|---|---|---|
| S1–S2 | **J1** | Cadrage, environnement, OpenAlex, filtres, accès, dédoublonnage, stockage | Corpus pilote reproductible, tests de filtres |
| S3–S4 | J2 | PDF/abstract, chunking, embeddings, Qdrant, RAG, fiches | 20 fiches citées, recherche sur corpus |
| S5–S6 | J3 | Affirmations, clustering, NLI, synthèse, contre-preuves | Synthèse multi-articles auditable, **V1 validée** |
| S7–S8 | J4 | Indicateurs temporels, baseline, modèles simples, scénarios | Tableau de tendances, rapport prospectif |
| S9–S10 | J5 | LangGraph, contrôle des preuves, backtesting, évaluation | Workflow V2, rapport de validation |
| S11–S12 | J6 | Interface, intégration, export PDF, Docker, tests, docs | Prototype démontrable, guide de lancement |

J1 à J3 doivent être terminés avant la prospective. GraphRAG, multimodal et modèles avancés viennent après validation du noyau V2.

## 8. Première étape : Jalon J1 (semaines 1 et 2)

**Objectif :** obtenir un corpus pilote d'articles, collecté de façon fiable et reproductible, avec des tests qui le prouvent. Rien d'autre (pas de LLM, pas de RAG) tant que ce socle n'est pas validé.

### 8.1 Cadrage
- Valider le cahier des charges.
- Choisir le sujet pilote précis et la période (**fait**, voir ci-dessous).
- Fixer le budget maximal (API, LLM, stockage) et vérifier les quotas et conditions d'utilisation d'OpenAlex.

**Sujet pilote retenu : IA explicable (XAI)**

| Paramètre | Valeur |
|---|---|
| Requête OpenAlex (titre + résumé) | `"explainable artificial intelligence" OR "explainable AI"` |
| Période | 2017–2025 (2025 = dernière année complète ; l'année en cours est exclue car incomplète) |
| Types | article, preprint, review |
| Langue | anglais |
| Coupures de backtesting (F17) | 31/12/2020, 31/12/2021, 31/12/2022, avec prévision sur les 2 années suivantes |

Raisons du choix : historique suffisant depuis 2017 pour les tests historiques (F14, F17, T05), débats connus dans la littérature (SHAP contre LIME, fidélité des explications) pour tester la détection de contradictions (F10–F12), forte part d'accès ouvert. Le RAG et les agents LLM ont été écartés pour le pilote car ils n'ont presque aucune publication avant 2023.

**Quota OpenAlex :** sans clé API, les requêtes partagent un budget gratuit de 0,10 $/jour par adresse IP. Une clé gratuite (1 $/jour) s'obtient sur https://openalex.org/settings/api-key et se place dans `OPENALEX_API_KEY` du fichier `.env`. Une requête de liste coûte environ 0,001 $.

### 8.2 Mise en place du projet
- Créer le dépôt Git et le backlog (F01–F17, NF01–NF09) avec priorités P0/P1/P2.
- Définir la structure : `backend/`, `frontend/`, `tests/`, `docs/`.
- Créer un environnement Python dédié et un fichier `.env` (hors dépôt) pour les clés et la configuration.

### 8.3 Connecteur OpenAlex (exigences F01 à F05)
- **F01 Filtres :** sujet, années début/fin, type, langue. Enregistrer la requête et la date de collecte.
- **F02 Dédoublonnage :** par DOI normalisé, puis identifiant source, puis titre + auteurs + année. Distinguer prépublication et version publiée.
- **F03 Statut d'accès :** texte intégral autorisé, résumé seul, métadonnées seules, échec.
- **F04 Provenance :** lien d'origine, licence, source, statut de rétractation.
- **F05 Robustesse :** pagination, gestion des quotas, retries bornés, timeouts, cache, signalement des résultats partiels.

### 8.4 Stockage
- PostgreSQL 16 via `docker-compose.yml`, accessible uniquement sur `127.0.0.1`.
- Tables : `research_sessions` (paramètres, filtre exact, statut, coût, doublons, exclusions), `papers` (métadonnées partagées entre sessions), `session_papers` (rang et statut d'accès observés lors de chaque collecte), `jobs`.
- Export du corpus de test en JSON et CSV.
- La connexion se configure avec `SCIFORECAST_DATABASE_URL`. Le nom est préfixé pour ne jamais utiliser par erreur un `DATABASE_URL` global d'un autre projet.
- Budget API par session : `MAX_COST_USD_PER_SESSION` (0,05 $ par défaut). Au-delà, la collecte s'arrête et la session est marquée `partial`.

### 8.5 Tests et validation (critère T01)
- 100 % des dates dans la plage demandée.
- Aucun doublon de DOI.
- Un statut d'accès renseigné pour chaque article.
- Gestion des erreurs API testée (timeout, quota, réponse vide).

### 8.6 Livrable J1
Démonstration du corpus pilote et des tests réussis, puis décision de passer au jalon J2 (extraction et RAG).

### 8.7 Lancer la collecte (état actuel du code)

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
copy ..\.env.example ..\.env     # puis renseigner OPENALEX_API_KEY, OPENALEX_MAILTO et le mot de passe PostgreSQL
pytest                           # tests du jalon J1 (sans accès réseau ni base réelle)
docker compose -f ..\docker-compose.yml --env-file ..\.env up -d
python -m sciforecast.cli init-db
python -m sciforecast.cli collect --max-results 100   # --no-db pour l'export fichiers seul
```

Le suivi des exigences est dans [docs/backlog.md](docs/backlog.md).

Le corpus est exporté dans `data/corpus/<id_session>/` :
- `session.json` : requête, filtres, URL interrogée, date de collecte, statistiques, coût, erreurs, indicateur de résultat partiel ;
- `papers.json` et `papers.csv` : articles retenus avec DOI, statut d'accès, licence, provenance et statut de rétractation ;
- `duplicates.json` et `exclusions.json` : doublons supprimés et articles exclus, avec la raison.

Le statut `full_text` signifie qu'OpenAlex signale une version ouverte légitime. Le téléchargement réel aura lieu au jalon J2 ; en cas d'échec, le statut passera à `retrieval_failed`.

## 8 bis. Jalon J2 : documents, index et fiches

Voir [docs/J2_rapport.md](docs/J2_rapport.md).

```powershell
cd backend
python -m sciforecast.cli ingest              # PDF ouverts -> fragments -> index Qdrant (reprenable)
python -m sciforecast.cli search "SHAP instability"
python -m sciforecast.cli fiches --limit 20   # fiches avec Groq (GROQ_API_KEY dans .env)
python -m sciforecast.cli fiches --reverify   # revérifier les citations sans rappeler le LLM
python scripts/audit_sample.py                # grille d'audit humain T02 -> data/audit/
```

Pour utiliser un LLM local à la place de Groq : `LLM_BASE_URL=http://localhost:11434/v1` et `LLM_MODEL=qwen3:4b` dans `.env`.

## 9. Critères de réussite globaux

| Test | Critère |
|---|---|
| T01 (F01–F05) | Dates conformes, aucun doublon DOI, statut d'accès pour chaque article |
| T02 (F06–F09) | 20 fiches auditées, au moins 90 % des affirmations soutenues, aucune référence inventée |
| T03 (F10–F12) | Synthèse d'au moins 20 articles, chaque thème sourcé, contradictions connues signalées |
| T04 (F13–F15) | Comptages reproductibles, au moins 3 scénarios avec hypothèses, preuves et indicateurs |
| T05 (F16–F17) | Au moins 3 fenêtres historiques, comparaison à une baseline, erreurs documentées |
| T06 (NF01–NF09) | Erreurs API, reprise, sécurité des clés, export, lancement reproductible via Docker |

## 10. Références techniques

- OpenAlex : https://docs.openalex.org/
- Semantic Scholar : https://www.semanticscholar.org/product/api
- Crossref : https://www.crossref.org/documentation/retrieve-metadata/rest-api/
- Unpaywall : https://unpaywall.org/products/api
- arXiv : https://info.arxiv.org/help/api/
- Europe PMC : https://europepmc.org/RestfulWebService
- LangGraph : https://docs.langchain.com/
- Qdrant : https://qdrant.tech/documentation/
- FastAPI : https://fastapi.tiangolo.com/
