# SciForecast AI

Plateforme de veille scientifique : elle collecte des articles, en tire des fiches citées, les synthétise et prévoit l'évolution d'un sujet, en gardant chaque affirmation reliée à un passage source.

[Démarrage avec Docker](#5-démarrage-rapide-docker) · [Cahier des charges](docs/cahier-des-charges.pdf) · [Rapport](docs/rapport.pdf) · [Architecture globale](docs/images/architecture-globale.png) · [Vidéo de démonstration](docs/videos/SciForecast_AI_Demonstration_V2.mp4)

## État du projet (2027-01-02)

| Jalon | Statut |
|---|---|
| J1 collecte | validé (T01) |
| J2 fiches | validé (T02, audit humain 95 %) |
| J3 synthèse | clos, **T03 non atteint** : fidélité 17/20 au mieux (seuil 18) sur 3 corpus ; divergences entre articles non fiables |
| J4 tendances, réseaux, scénarios | fait ; hypothèses des scénarios à relire par une personne |
| J5 tests historiques, preuves | T05 atteint ; recherche de contre-preuves non faite |
| J6 intégration | fait (T06) : **15 services Docker**, deux orchestrateurs, observabilité (Prometheus/Grafana/W3C `traceparent`), broker RabbitMQ, manifestes `k8s/`, test de l'interface |

Les anciens rapports par jalon restent consultables dans l’historique Git. Les commandes complémentaires figurent dans le [guide des scripts](backend/scripts/README.md).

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

**Ce que SciForecast AI garde d'une nouvelle recherche :** uniquement les articles qui ont un résumé valide et au moins une citation, les plus cités d'abord. L'analyse porte sur ces résumés ; aucun PDF n'est téléchargé. Cette règle vaut aussi pour les nouvelles analyses des anciennes sessions. Les anciens résultats restent archivés.

Aucun paywall n'est contourné. Crossref et doi.org sont aussi contactés, mais seulement pour vérifier les références (commande `verify`), jamais pour ajouter des articles. Les tendances utilisent les comptes de publications d'OpenAlex, sans télécharger d'articles.

---

## 1. Architecture

```
Navigateur ──► web (nginx + React) ──► Traefik (rate-limit, LB) ──► api / api2 (orchestrateurs FastAPI)
                    :8078               :8079                             │  état des traitements : PostgreSQL
                                                                          │  événements : RabbitMQ (:15672)
                                                                          │  appels HTTP internes + traceparent
          ┌──────────────┬──────────────┬─────────────────┬──────────────┬──────────────┬─────────────┐
     collection         rag          analysis          synthesis       forecast        report
   (OpenAlex)    (résumés, index,   (fiches LLM)      (synthèse LLM)  (tendances,     (rapport PDF)
                  embeddings)                                          prévisions)
        │             │                 │                 │               │
   PostgreSQL      Qdrant            Groq API          Groq API        OpenAlex
                                  (+ rag : recherche) (+ rag : embeddings)

Observabilité : /metrics (tous les services + Traefik) ──► Prometheus (:9090) ──► Grafana (:3000)
Toutes les données de travail sont des fichiers JSON dans data/ (monté dans les conteneurs).
```

| Service | Rôle | Technologies |
|---|---|---|
| `web` | Interface | React 19, TypeScript, Vite 8, Tailwind CSS 4, Recharts 3, React Router 7 ; servie par nginx 1.27 |
| `traefik` | Passerelle, limitation de débit (`rate-limit`), répartition de charge entre `api` et `api2` | Traefik v3.4 (configuration par fichier, `--metrics.prometheus=true`) |
| `api`, `api2` | Orchestrateurs : authentification par compte, sessions, enchaînement des étapes, publication d'événements, `/metrics` | FastAPI, Pydantic 2, httpx |
| `collection` | Collecte OpenAlex | httpx, SQLAlchemy 2, psycopg 3 |
| `rag` | Découpage et indexation des résumés ; seul service qui charge les modèles d'embeddings | PyMuPDF, fastembed, qdrant-client |
| `analysis` | Fiches scientifiques | client LLM maison (API compatible OpenAI) |
| `synthesis` | Synthèse multi-articles | client LLM, NumPy |
| `forecast` | Tendances, mots-clés, prévisions | NumPy, httpx |
| `report` | Rapport PDF | PyMuPDF (HTML vers PDF) |
| `postgres` | Sessions, articles, état des traitements (`api_jobs`) ; schémas logiques dans `db/init_schemas.sql` | PostgreSQL 16 |
| `qdrant` | Index vectoriel hybride | Qdrant v1.20 |
| `rabbitmq` | Message broker : événements durables du pipeline (`sciforecast.events` → `sciforecast.pipeline.events`) | RabbitMQ 3.13 Management |
| `prometheus` | Collecte des métriques `/metrics` des 9 cibles (`api`, `api2`, 6 services, `traefik`) | Prometheus v3.2 |
| `grafana` | Tableaux de bord d'observabilité pré-provisionnés (`observability/grafana/`) | Grafana 11.5 |

Chaque service reçoit les clés et les volumes dont il a besoin. Les appels internes utilisent un jeton et un disjoncteur qui marque une pause de 30 secondes après trois échecs. Un verrou PostgreSQL limite l’exécution à un traitement à la fois, y compris avec deux orchestrateurs.

### Microservices

Les 6 services métier et les 2 orchestrateurs utilisent la même image Python (`sciforecast-backend:local`, construite depuis `python:3.12.16-slim`). Chaque service est une application FastAPI lancée par Uvicorn. Son code est dans `backend/sciforecast/services/` et appelle les modules métier sans les modifier.

| Microservice | Port interne | Routes | Étape | Clés et données accessibles |
|---|---|---|---|---|
| `collection` | 8092 | `POST /collect`, `GET /suggest` | Collecte | clé OpenAlex, PostgreSQL ; écrit `data/corpus` et le cache ; lit l'annulation dans `api_jobs` |
| `rag` | 8093 | `POST /ingest/{session}`, `POST /search`, `POST /embed` | 1. Ingestion | Qdrant ; seul service à charger les modèles d'embeddings (~370 Mo) |
| `analysis` | 8094 | `POST /fiches/{session}` | 2. Fiches | clé Groq ; appelle `rag` pour la recherche ; écrit `data/fiches` |
| `synthesis` | 8095 | `POST /synthesis/{session}` | 3. Synthèse | clé Groq ; appelle `rag` pour les embeddings ; écrit `data/synthesis` |
| `forecast` | 8091 | `POST /trends/{session}` | 4. Tendances | clé OpenAlex ; lit le corpus, écrit `data/trends` |
| `report` | 8090 | `GET /reports/{session}.pdf` | Rapport | `data/` en lecture seule, aucune clé externe |

Chaque service expose aussi `GET /health`, public, utilisé par Docker pour l'état « healthy ». Ses autres routes exigent l'en-tête `X-Internal-Token` (`SCIFORECAST_INTERNAL_TOKEN`), comparé à temps constant.

Services d'infrastructure :

| Service | Image | Port sur la machine (127.0.0.1) | Rôle |
|---|---|---|---|
| `web` | nginx 1.27 (build Node 22) | 8078 | interface React ; relaie `/api` vers Traefik |
| `traefik` | traefik v3.4 | 8079 (tableau de bord) | passerelle, `rate-limit`, tourniquet entre `api` et `api2`, contrôle de santé, métriques Prometheus |
| `api`, `api2` | `sciforecast-backend:local` | 8077 (`api`) | orchestrateurs : comptes, sessions, enchaînement des étapes, publication RabbitMQ ; aucune clé externe |
| `postgres` | postgres:16-alpine | 5432 | sessions, articles, état des traitements et verrou partagé |
| `qdrant` | qdrant/qdrant:v1.20.0 | 6333 | index vectoriel hybride |
| `rabbitmq` | rabbitmq:3.13-management-alpine | 15672 (console) | message broker durable (`sciforecast.events` → `sciforecast.pipeline.events`) |
| `prometheus` | prom/prometheus:v3.2.1 | 9090 | collecte des métriques `/metrics` (9 cibles) |
| `grafana` | grafana/grafana:11.5.2 | 3000 | tableau de bord pré-provisionné (`SciForecast AI`) |

Fonctionnement entre services :
- **Appels** : l'orchestrateur appelle les services en HTTP avec `httpx.AsyncClient`, par leur nom dans le réseau Docker (par exemple `http://rag:8093`).
- **Disjoncteur** (`services/common.py`) : 3 échecs consécutifs (erreur réseau, délai dépassé ou réponse 5xx) l'ouvrent. Il refuse ensuite les appels pendant 30 s, puis laisse passer un seul appel d'essai. L'orchestrateur répond alors 503 avec la cause.
- **Repli monolithique** : si l'adresse d'un service n'est pas configurée (`SCIFORECAST_<SERVICE>_URL`), l'orchestrateur appelle le module Python directement. C'est le cas des tests et de la ligne de commande.
- **Limite** : deux orchestrateurs n'accélèrent ni les fiches ni la synthèse, car la limite est le quota gratuit de Groq.

## 2. Le parcours d'une session

L'utilisateur saisit une requête dans « Nouvelle recherche » : c'est la **collecte**. L'onglet « Traitements » enchaîne ensuite l'ingestion, les fiches et les tendances ; la **synthèse** se lance depuis l'onglet « Fiches », sur les articles choisis. Le **rapport PDF** assemble le tout.

### Étape 0 : collecte (service `collection`, sans LLM)

Formulaire : sujet de recherche, mots-clés facultatifs (au moins un doit apparaître), années, nombre d'articles (500 au plus), citations minimum facultatif, types.

1. **Filtres et tri chez OpenAlex** : recherche sur titre et résumé, `has_abstract:true`, `cited_by_count:>0`, période, types, langue ; tri `cited_by_count:desc,publication_date:desc` ; pages de 100.
2. **Revérification à la réception** : résumé reconstruit, nettoyé (balises, entités) et refusé s'il est vide ou générique (« No abstract available », « N/A »…) ; citations nulles ou absentes refusées ; années, types, langue, rétractations.
3. **Pertinence** : un article est écarté si ni le sujet ni un mot-clé n'est dans le titre et que le sujet n'apparaît qu'une fois, dans le dernier tiers du résumé (sigles introduits comptés). Règle textuelle, pas un jugement scientifique.
4. **Dédoublonnage** : DOI normalisé, puis identifiant OpenAlex, puis titre + premier auteur + année ; les citations des doublons ne sont pas additionnées.
5. **Pagination jusqu'à l'objectif** : le nombre demandé est le nombre d'articles **valides**. La collecte s'arrête aussi quand les résultats sont épuisés, ou sur budget, erreur ou annulation ; la raison et le nombre réel sont affichés.
6. **Classement final** par citations décroissantes (le plus récent d'abord à égalité).

La progression (valides, examinés, écartés par motif, doublons) s'affiche pendant la collecte. Sorties : `data/corpus/<session>/` (`papers.json`, `papers.csv`, doublons, exclusions avec leur raison, `progress.json`) et tables PostgreSQL.

**Limite importante** : classer par citations favorise les travaux anciens. Les articles de l'année en cours, souvent sans citation, sont en grande partie exclus. Les tendances et prévisions (étape 4) ne sont pas concernées : elles comptent toutes les publications chez OpenAlex, sans ces filtres.

### Étape 1 : extraction et indexation des résumés (service `rag`, sans LLM) : le RAG

- **Source unique** : le résumé fourni par OpenAlex. Aucun PDF d’article n’est téléchargé ni lu, même si un lien est disponible. Sans résumé exploitable, l’article ne peut pas servir à l’analyse.
- **Fragments** : 1 200 caractères avec 200 de chevauchement, alignés sur des limites de mots.
- **Index hybride** dans Qdrant :
  - vecteurs denses `BAAI/bge-small-en-v1.5` (384 dimensions, licence MIT), calculés sur CPU avec fastembed (ONNX) ;
  - vecteurs creux `Qdrant/bm25` pour les mots-clés ;
  - les deux classements sont fusionnés par rangs (RRF).
- **Reprenable** : un article déjà traité est sauté, un index déjà à jour n'est pas réencodé, et relancer avec moins d'articles ne retire pas ceux déjà ingérés.
- **Sorties** : `data/documents/<session>/` (`documents.jsonl`, `chunks.jsonl`) et la collection Qdrant.

### Étape 2 : fiches scientifiques (service `analysis`, LLM)

Pour chaque article (les plus cités d'abord ; dans les sessions antérieures, ordre de pertinence ; au plus 20 nouvelles fiches par lancement) :

1. **Recherche** des fragments utiles dans l'index, limitée à cet article (RAG).
2. **Rédaction** par le LLM `openai/gpt-oss-120b` (Groq, gratuit) d'une fiche en JSON : objectif, méthode, données, résultats, limites, perspectives. Chaque affirmation cite ses fragments et 1 à 3 citations exactes, et porte un type : résultat, opinion, prédiction ou description.
3. **Vérification par le code** : les citations doivent exister mot pour mot dans les fragments cités, sans « … » ; si le modèle ajoute « … » en début/fin d'un extrait contigu ou joint deux extraits valides par « … », ils sont nettoyés ou découpés automatiquement avant vérification (chacun devant figurer mot pour mot dans la source). Les nuances (« may », « can », « possible ») et les liens de cause (« causes », « leads to », « resulting in ») sont contrôlés, avec exception si « several » est précisé par une fraction exacte (`4/30`) ou si « most » est un superlatif (`the most …`). Le chevauchement entre fragments est dédupliqué pour les citations à cheval et le contexte d'attribution ; `reverify()` ne réintègre pas en silence une affirmation jamais relue quand la relecture est déjà faite.
4. **Relecture indépendante** par un second modèle d'une autre famille, `qwen/qwen3.8-27b` (Groq) : chaque affirmation est jugée contre ses seules citations (les formules d'attribution neutres comme « The paper/review notes… » sont admises). Les erreurs JSON Groq (`json_validate_failed`, `Failed to generate JSON`) sont réessayées. Seules les affirmations « supported » restent ; les autres sont gardées à part avec la raison (F16). Si une fiche ressort avec 0 affirmation malgré des rejets réparables, la passe de complétude `safe_repair()` est tentée automatiquement (chaque tentative échouée remplace l'entrée d'origine au lieu de la compter deux fois).

Sorties : `data/fiches/<session>/fiche-v4/<article>.json` et `.md`.

### Étape 3 : synthèse des articles choisis (service `synthesis`, LLM)

Dans l'onglet « Fiches », l'utilisateur coche de 2 à 20 articles, puis clique sur « Générer la synthèse ». Le traitement ingère ces articles si besoin, génère leurs fiches manquantes, puis fait la synthèse de ces seuls articles. Une estimation des requêtes Groq s'affiche avant le lancement. Une nouvelle synthèse remplace celle affichée ; la précédente est gardée dans `data/synthesis/<session>/history/`.

La version `synthesis-v6` exige une fiche relue par article sélectionné et retrouve les citations dans les résumés d’origine. Elle exclut les comparaisons sans sources distinctes (règle unifiée entre `fusion.py` et `quality.py`) et les chiffres absents des extraits (`_norm_numbers` unifié, séparateurs de milliers comme `1,725` normalisés ; années de publication admises dans les conditions de comparabilité). L'attribution passive `suggested by` n'est pas traitée comme une atténuation et les lacunes (`gaps`) ne sont pas tenues de répéter `may`/`can`. Les identifiants bruts (`W...#...`, entre crochets ou parenthèses) présents dans la prose sont remplacés par un libellé lisible (`“Titre court” (année)`, sans répétition adjacente). L'aperçu de repli `source_overview` conserve les extraits sources. Les intitulés thématiques proposés par le LLM sont conservés lorsqu'ils sont neutres et ancrés dans les affirmations retenues (repli sur un titre générique sinon). Le nombre d’articles et les preuves des thèmes sont recalculés après les rejets. Les citations sont consultables sous les phrases. La relecture automatique reste faillible.

1. **Affirmations** extraites des fiches ; doublons d'un même article retirés par embeddings (même modèle BGE, distance cosinus).
2. **Thèmes** proposés par le LLM, puis chaque affirmation rangée dans un thème principal et éventuellement un second. Un corpus trop grand pour la limite gratuite de Groq (8 000 tokens par minute) est découpé, puis les thèmes sont fusionnés.
3. **Analyse de chaque thème** : résumé, points partagés (au moins deux articles distincts), relations (contradiction ou nuance, avec conditions de comparabilité), lacunes.
4. **Tensions entre thèmes** recherchées sur toutes les affirmations.
5. **Contrôles du code** : chaque phrase cite des affirmations existantes du thème ; le langage de consensus (« consensus », « widely agreed »…) est refusé ; les nuances et chiffres des affirmations doivent être conservés.
6. **Double relecture** : chaque phrase et chaque relation sont revues par Qwen puis par le rédacteur ; seules les phrases acceptées par les deux restent.
7. **Couverture** : les articles absents des thèmes sont réaffectés une fois, puis reçoivent au plus 2 phrases « apport de l'article », relues de la même façon.

La synthèse et sa couverture sont enregistrées dans `data/synthesis/<session>/`. Le rapport J3, disponible dans l’historique Git, documente les limites de la détection des divergences.

### Étape 4 : tendances et prévision (service `forecast`, sans LLM)

- **Séries** : comptes annuels lus dans OpenAlex avec `group_by` (aucun article téléchargé). L'indicateur principal est la **part** du sujet dans sa sous-discipline de référence, choisie automatiquement (la plus fréquente parmi les travaux de la requête ; fenêtre élargie aux 10 dernières années complètes si la période de recherche fait moins de 5 ans ou inclut l'année en cours). L'indicateur secondaire **`share_all`** (`sujet / total OpenAlex`) est aussi calculé pour détecter les distorsions de la sous-discipline. Les variations brutales du total OpenAlex (`|Δ| > 12 %`, hausse ou baisse) **et** du dénominateur de référence (`> ±20 %`, `denominator_break`) sont signalées ; l'année en cours, incomplète, est exclue.
- **Modèles** de prévision, écrits avec NumPy :
  - `naive` : dernière valeur, la baseline obligatoire ;
  - `drift` : marche aléatoire avec dérive ;
  - `log_linear` : tendance exponentielle sur les 5 dernières années ;
  - `holt_damped` : lissage de Holt à tendance amortie (`beta` plafonné à `0,5` pour limiter le sur-ajustement sur les séries courtes ou bruitées).
- **Choix du modèle par horizon** : chaque horizon conserve ses propres métriques dans `by_horizon`. Chaque candidat est comparé à la dernière valeur connue aux mêmes quatre dates de prévision. Il doit réduire l’erreur absolue moyenne d’au moins 10 % et gagner sur au moins trois dates. Les quasi-ex æquo (`MAE ≤ 1,01 × min`) sont départagés par le nombre de victoires puis la MAPE. Des alertes signalent les horizons utilisant des modèles différents et toute extrapolation marquée (`> 2×` ou `< 0,5×` la dernière part complète). Ces seuils sont des règles de prudence, sans garantie statistique. Les données de l’année en cours restent provisoires et sont exclues des calculs. Les observations sont les comptes révisés par OpenAlex.
- **Incertitude** : il faut au moins huit erreurs de la procédure complète au même horizon. À chaque coupure la sélection est rejouée avec les seules cibles connues. Le rayon est l’erreur absolue de rang plafond de 0,8 × (n + 1) dans la série triée. L’intervalle est borné entre 0 et 100 %. Le niveau de 80 % est indicatif et ne garantit aucune couverture future.
- **Historique trop court** : avec moins de 5 années utilisables (sujet récent ou étroit), la série est affichée mais aucune prévision n'est faite ; avec 5 années, la prévision est la dernière valeur, sans test possible.
- **Mots-clés** émergents et en recul (**en part relative**), calculés de façon prudente quand OpenAlex tronque ses listes, sur quatre périodes ancrées sur la dernière année complète (par ex. 2018-2020, 2021-2022, 2023-2024, 2025 en 2026 ; décalées d'un an en 2027). Les mots-clés qui reprennent la requête sont exclus, au singulier comme au pluriel. Un mot classé « en recul (part relative) » peut continuer de croître en nombre annuel d'articles.
- Les tendances du pilote XAI publiées en J4 et les tests historiques J5 gardent leurs règles d'origine (résultats reproductibles).
- Sorties : `data/trends/<session>/`.

#### Comparaison des modèles en pratique (`strict-v1`)

Oui : les 4 modèles (`naive`, `drift`, `log_linear`, `holt_damped`) sont mis en concurrence à **origine glissante** (sans accès au futur) sur les **4 mêmes dernières dates** connues, séparément pour chaque horizon (`1 an`, `2 ans`). Un modèle ne remplace `naive` que s'il réduit la MAE d'au moins **10 %** **et** gagne sur au moins **3 dates sur 4** (quasi-ex æquo à `≤ 1 %` de MAE départagés par victoires puis MAPE) ; sinon `naive` est conservé. Le tableau « Prévisions rejouées sur les années passées » rejoue la sélection à chaque coupure passée pour mesurer MAE, biais moyen et couverture de l'intervalle empirique à 80 % (calculé à partir de 8 erreurs au même horizon).

Exemples observés sur les sessions locales :

| Session | Sujet | Résultat de la comparaison (`h = 2 ans`) |
|---|---|---|
| `20261229T213704Z-3b3b18` | `machine learning` AND `deep learning` | `drift` fait mieux en MAE (`0,4562` pt contre `0,4802` pt), mais gagne seulement `2 / 4` dates (−5 %) → rejeté, **`naive` conservé** |
| `20261229T161353Z-980ff3` | `artificial intelligence` OR `machine learning` | **`drift` retenu** sur `h = 1` (`3 / 4`) et `h = 2` (`4 / 4`, MAE `1,152` pt contre `3,8138` pt pour `naive`) |
| `20261230T151733Z-a6624e` | `artificial intelligence` (calcul historique sur 2010–2025) | Avec le départage des quasi-ex æquo, **`holt_damped`** (`4 / 4` victoires) est retenu sur `h = 1` et `h = 2` au lieu de basculer vers `log_linear` (`3 / 4`) pour `0,000006` d'écart de MAE |

*Limite* : cette comparaison garantit la discipline sur le passé récent, pas l'exactitude future (ruptures de couverture OpenAlex, dénominateur instable ou extrapolation rapide, signalés par des alertes dans l'interface et le PDF).

### Après les étapes : rapport PDF (service `report`)

Le bouton « Rapport PDF » assemble paramètres, corpus et exclusions, fiches avec citations tronquées, synthèse, tendances (alignées sur `strict-v1` : colonne « Retenu (critère strict) », `wins / n`, colonne « Modèle » et détail `by_horizon`, part `share_all`, alertes `denominator_break`, biais moyen issu de `evaluation`, mots-clés en parts relatives filtrés sur `MIN_DECLINE_COUNT`), limites et bibliographie. Chaque partie indique son statut de validation. Le PDF est produit avec PyMuPDF à partir de HTML échappé.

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
| Infrastructure | Docker Compose (15 services), Traefik v3.4, nginx 1.27, RabbitMQ 3.13, Prometheus v3.2, Grafana 11.5, manifestes Kubernetes (`k8s/`) |
| Tests, qualité | pytest (414 tests collectés : 413 réussis, 1 ignoré, sans réseau), Playwright avec Chrome (test de l'interface), GitHub Actions |



## 5. Démarrage rapide (Docker)

Prérequis : Docker Desktop lancé, et un fichier `.env` créé à partir de `.env.example` avec :
- `OPENALEX_API_KEY` et `OPENALEX_MAILTO` (clé gratuite : https://openalex.org/settings/api-key) ;
- `GROQ_API_KEY` (clé gratuite : https://console.groq.com/keys) ;
- `POSTGRES_PASSWORD` ;
- `SCIFORECAST_API_TOKEN` et `SCIFORECAST_INTERNAL_TOKEN` (deux longues valeurs aléatoires).

```powershell
docker compose up -d --build        # construit les images et lance les 15 services
docker compose ps                   # tous doivent être « healthy »
```

- **Interface web** sur http://127.0.0.1:8078. À la première ouverture, utilisez la clé d’installation `SCIFORECAST_API_TOKEN` du fichier `.env` pour créer le compte administrateur. Si cette clé était partagée, remplacez-la par une nouvelle valeur aléatoire avant le démarrage. Gardez-la privée, car elle donne aussi les droits d’administration aux scripts.
- API : http://127.0.0.1:8077 (documentation interactive : `/docs`, santé : `/health`, métriques Prometheus : `/metrics`).
- Tableau de bord Traefik : http://127.0.0.1:8079/dashboard/.
- **RabbitMQ Management** : http://127.0.0.1:15672 (défaut local : `sciforecast` / `sciforecast-local`, surchargeable via `RABBITMQ_USER` / `RABBITMQ_PASSWORD`).
- **Prometheus** : http://127.0.0.1:9090 (`/targets` : 9 cibles `up`).
- **Grafana** : http://127.0.0.1:3000 (défaut local : `admin` / `sciforecast-local`, surchargeable via `GRAFANA_ADMIN_USER` / `GRAFANA_ADMIN_PASSWORD`) → *Dashboards → SciForecast AI*.
- **Qdrant Dashboard** : http://127.0.0.1:6333/dashboard.
- Les ports n'écoutent que sur 127.0.0.1. Les données restent dans `data/`, hors Git.

### Accès et utilisation

Une fois le compte administrateur créé, toute personne ayant accès à l’interface peut choisir **Créer mon compte**, saisir son adresse e-mail et confirmer un mot de passe de 12 à 256 caractères. L’inscription ouvre immédiatement l’espace client sans validation de l’adresse e-mail. Dans **Gestion des clients**, l’administrateur peut rechercher un compte par adresse e-mail, filtrer les comptes par statut, suspendre un accès ou le réactiver. Chaque utilisateur peut cliquer sur son initiale, ouvrir **Mon compte** et changer son mot de passe. Le changement de mot de passe ou la suspension du compte révoque toutes ses connexions. La réactivation permet une nouvelle connexion.

Les clients consultent le même catalogue en lecture seule, y compris les études en cours. L’étude la plus récente s’ouvre automatiquement. Changez d’étude avec le sélecteur, puis ouvrez **Fiches**, **Synthèse** ou **Tendances et prévisions**. Le rapport PDF est accessible aux deux rôles.

Les deux API partagent les tables `sf_accounts` et `sf_logins` dans PostgreSQL. En local sans `SCIFORECAST_DATABASE_URL`, les comptes sont enregistrés dans `data/accounts.sqlite3`. Les mots de passe sont hachés avec PBKDF2 et un sel individuel. La connexion expire au bout de huit heures. Après cinq échecs, attendez cinq minutes. Pour un déploiement derrière un proxy HTTPS, activez `SCIFORECAST_SECURE_COOKIE=true`.

### Mon compte et vérification par e-mail

Ouvrez **Mon compte** en cliquant sur vos initiales. Le prénom et le nom sont facultatifs et modifiables. La modification du mot de passe demande le mot de passe actuel. Les comptes existants conservent leurs identifiants lors de la mise à jour.

- **Changer mon adresse e-mail** demande le mot de passe actuel et un code reçu sur la nouvelle adresse. La validation remplace l’adresse de connexion et déclenche une notification à l’ancienne adresse.
- **Mot de passe oublié ?** est disponible depuis la connexion et dans **Mon compte**. Saisissez le code envoyé à l’adresse du compte et confirmez un nouveau mot de passe.
- Un code contient huit chiffres, expire après 15 minutes et accepte cinq essais. Attendez une minute entre les demandes. Un nouveau code remplace le précédent pour la même opération. Après une modification de l’adresse ou du mot de passe, toutes les sessions et les codes du compte sont révoqués.

#### Activer l’envoi des codes

**Sous Windows avec Docker Desktop**, attendez la fin des traitements puis ouvrez [Configurer-emails.cmd](Configurer-emails.cmd) à la racine du projet. L’assistant utilise Python dans `backend/.venv` et le fichier `.env` existant.

1. Indiquez le serveur, le port et le chiffrement de votre fournisseur SMTP. Les valeurs proposées correspondent à Gmail.
2. Saisissez l’adresse autorisée à envoyer les codes. Laissez l’identifiant vide si cette adresse sert aussi à la connexion. Pour Gmail, utilisez un [mot de passe d’application Google](https://support.google.com/accounts/answer/185833?hl=fr) dans **Secret SMTP**.
3. Cliquez sur **Tester et activer dans Docker**. L’assistant vérifie la connexion chiffrée et les identifiants sans envoyer de message, contrôle les paramètres des deux API, puis enregistre le secret dans le fichier local `.env` et recrée les deux API. Gardez ce fichier privé.
4. Depuis **Mon compte**, demandez un nouveau code pour vérifier la réception.

**Configuration manuelle** — Renseignez les valeurs de votre fournisseur dans le fichier local `.env`. Utilisez une adresse d’expédition autorisée et conservez le secret SMTP hors du dépôt.

```dotenv
SCIFORECAST_SMTP_HOST=smtp.example.org
SCIFORECAST_SMTP_PORT=587
SCIFORECAST_SMTP_SECURITY=starttls
SCIFORECAST_SMTP_USER=compte@example.org
SCIFORECAST_SMTP_PASSWORD=
SCIFORECAST_SMTP_FROM=compte@example.org
```

Pour une connexion TLS dès l’ouverture, utilisez `ssl` et le port `465`. Les deux API doivent partager le même `SCIFORECAST_API_TOKEN`. Après configuration, appliquez les paramètres avec `docker compose up -d --no-deps --force-recreate api api2`. Sans serveur SMTP, l’inscription, la connexion, le profil et le changement de mot de passe avec le mot de passe actuel restent disponibles. Les opérations nécessitant un code signalent l’absence de configuration.

### Préparer une étude en tant qu’administrateur

La recherche ouvre les articles dès qu’elle est terminée. Lorsque vous lancez une génération, la page correspondante affiche la progression puis les résultats. Si vous lancez les fiches et les tendances ensemble, les articles apparaissent dès que les fiches sont prêtes, puis les prévisions s’ouvrent à la fin du calcul. Vous pouvez changer de page sans interrompre le travail. La navigation automatique s’arrête alors.

1. **Nouvelle recherche** : sujet, mots-clés, années, nombre d'articles. La progression s'affiche en direct.
2. **Traitements** : ingestion, fiches et tendances. L'ingestion porte par défaut sur toute la session ; les fiches vont jusqu'à 20 nouvelles par lancement, à cause du quota. Une estimation des requêtes Groq s'affiche avant le lancement, puis l'avancement (« Fiche 7 / 20 », passe de la synthèse).
3. **Fiches** : articles classés par citations, tri possible par année ; filtres par années, présence d'une fiche et **mot-clé commun** (mots-clés attribués par OpenAlex, présents dans au moins deux articles, avec leur nombre). Un clic ouvre l'article et son résumé. Choisissez un mot-clé commun, cochez de 2 à 20 articles, puis « Générer la synthèse » : des articles sur la même question donnent des thèmes partagés. Avant le lancement, un avertissement signale les articles choisis qui ne partagent aucun mot-clé avec les autres (indication, pas une certitude ; les sessions antérieures gardent le tri par pertinence et le filtre d'accès).
4. **Fiche**, **Synthèse**, **Tendances et prévisions**, puis **Rapport PDF**.

Les sessions dont les fiches ont été auditées (pilote J3) sont figées : les traitements y sont refusés (409).

### Routes principales

Les routes métier exigent une connexion. L’interface utilise un cookie HttpOnly et envoie `X-SciForecast: 1` pour les opérations d’écriture. Les scripts administratifs peuvent employer `Authorization: Bearer <SCIFORECAST_API_TOKEN>`. Les routes de recherche, de suivi des traitements et d’export JSON sont réservées à l’administration.

Le navigateur consulte `GET /auth/status` avant la première installation. Seule la clé d’installation autorise `POST /auth/setup`. L’inscription publique via `POST /auth/register` crée exclusivement des comptes clients. La connexion passe par `POST /auth/login` avec `email` et `password`, puis `GET /auth/me` et `POST /auth/logout`. L’administrateur utilise `GET` et `POST /auth/clients` ainsi que `PATCH /auth/clients/{id}` pour modifier le champ `active`.

| Route | Rôle |
|---|---|
| `GET /suggestions?q=` | Suggestions de requête pendant la saisie (mots-clés OpenAlex) |
| `POST /research-sessions` | Lancer une collecte (renvoie un traitement suivi) |
| `GET /research-sessions/{id}/progress` | Compteurs de la collecte |
| `GET /sessions/{id}/pipeline/progress` | Avancement des fiches et de la synthèse |
| `GET /research-sessions`, `GET /research-sessions/{id}` | Sessions, état d'une session |
| `GET /jobs/{id}`, `POST /jobs/{id}/cancel` | Suivre ou annuler un traitement |
| `POST /sessions/{id}/pipeline` | Étapes `ingest`, `fiches`, `synthesis`, `trends` ; `paper_ids` (2 à 20) limite les trois premières aux articles choisis |
| `GET /sessions/{id}/papers` | Articles : `sort` (rank, year, citations), `order`, `year_min`, `year_max`, `has_fiche`, `access`, `q`, `keyword`, pagination ; `shared_keywords` : mots-clés communs à au moins deux articles |
| `GET /sessions/{id}/selection-check?papers=W1,W2` | Avant la synthèse : mots-clés communs aux articles choisis et articles sans lien avec les autres |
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
                                    # repair, backtest, scenarios, networks, verify, report, paper-keywords
```

Une session collectée avant l'ajout des mots-clés d'articles les récupère avec `docker compose exec collection python -m sciforecast.cli paper-keywords --session <id>` (consultations gratuites par identifiant ; seul le champ `keywords` de `papers.json` change).

Avec les services Docker lancés, ajoutez `SCIFORECAST_QDRANT_URL=http://127.0.0.1:6333` dans `.env` pour partager l'index.

### Tests

```powershell
cd backend; .venv\Scripts\python -m pytest -q            # 414 tests (413 réussis, 1 ignoré), aucun appel réseau
cd frontend; npm run build                                  # types et compilation
cd frontend; node e2e/smoke.mjs ..\.env                     # interface dans Chrome (stack Docker lancée)
powershell backend\scripts\ha_check.ps1                     # haute disponibilité des deux orchestrateurs
```

L'intégration continue (`.github/workflows/ci.yml`) lance les tests du backend, la compilation de l'interface et la construction des images, sans secret.

Pour vérifier une session complète depuis la racine du projet, indiquez son identifiant dans `SMOKE_SESSION`. La session doit contenir au moins deux fiches relues, une synthèse et des prévisions. Ces commandes vérifient l’interface, les citations et le PDF à partir des résultats existants.

```powershell
$env:SMOKE_SESSION = '20261229T211146Z-d61e90'
$env:SMOKE_STRICT = '1'
$out = "frontend/e2e-out/$env:SMOKE_SESSION"
node frontend/e2e/smoke.mjs .env $out
if ($LASTEXITCODE -ne 0) { throw "Échec du test navigateur" }
backend/.venv/Scripts/python backend/scripts/check_session_results.py $env:SMOKE_SESSION "$out/rapport.pdf"
```

## 6. Organisation du dépôt

```
backend/sciforecast/
  observability.py  métriques Prometheus (/metrics) et propagation W3C traceparent / X-Request-ID
  api/          orchestrateur FastAPI, authentification (auth.py, account_mail.py), état des traitements
  services/     les 6 services métier, broker.py (RabbitMQ HTTP) et règles communes
  connectors/   client OpenAlex          collect.py, dedup.py   collecte et dédoublonnage
  documents/    découpage des résumés en fragments
  index/        index Qdrant hybride (local ou serveur distant)
  llm/          client LLM compatible OpenAI
  analysis/     fiches et réparation des citations
  synthesis/    affirmations, doublons, synthèse, quality.py (nettoyage IDs, titres ancrés)
  trends/       séries, modèles, strict.py, presentation.py, backtesting, mots-clés, réseaux, scénarios
  verify/       références, rétractations, soutien textuel
  report/       rapport PDF            storage/   tables PostgreSQL
backend/tests/      tests pytest (dont test_defense_improvements.py et test_architecture_v1.py)
backend/scripts/    exploitation (racine), audits/évaluations (audit/), données/tendances (trends/)
frontend/           React (src/), tests navigateur (e2e/), logo (public/, design/)
docs/               cahier des charges et rapport en PDF, architecture et captures dans images/, vidéo de démonstration dans videos/
traefik/            configuration de la passerelle (rate-limit, LB)
observability/      configuration Prometheus et dashboards Grafana pré-provisionnés
db/                 init_schemas.sql (isolation logique des schémas PostgreSQL)
k8s/                manifestes Kubernetes prêts au déploiement (namespace, config, gateway, microservices)
data/               données locales des sessions, résultats et caches (hors Git)
Configurer-emails.cmd  assistant Windows de configuration SMTP
```

## 7. Principes appliqués

- **Traçabilité** : chaque affirmation d'une fiche cite un fragment et une citation exacte vérifiée par le code ; chaque phrase de synthèse cite des affirmations.
- **Accès légal** : seuls les résumés sont analysés. Le PDF généré est le rapport de la session.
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
