# Rapport du jalon J1 : corpus pilote et collecte

Date : 2026-12-07. Statut : **à valider par le porteur du projet**.

## Corpus pilote retenu

| Paramètre | Valeur |
|---|---|
| Session | `20261207T192859Z-f44a6e` (dossier `data/corpus/` et base PostgreSQL locale) |
| Sujet | IA explicable (XAI) |
| Filtre OpenAlex | `title_and_abstract.search:"explainable artificial intelligence" OR "explainable AI"`, `publication_year:2017-2025`, `is_paratext:false`, `type:article\|preprint\|review`, `language:en` |
| Autres paramètres | `include_pulled=true` (travaux retirés demandés pour être tracés puis exclus) |
| Classement | pertinence OpenAlex |
| Résultats OpenAlex | 17 673 travaux correspondent au filtre |
| Corpus retenu | 100 articles (les 100 plus pertinents) |
| Coût | 0,001 $ |

### Composition

| Statut d'accès | Articles |
|---|---|
| Texte intégral signalé ouvert | 85 |
| Résumé seul | 7 |
| Métadonnées seules (exclus de l'analyse de contenu) | 8 |

Années : 2017 : 1, 2018 : 1, 2019 : 9, 2020 : 11, 2021 : 20, 2022 : 21, 2023 : 18, 2024 : 11, 2025 : 8. Deux articles n'ont pas de DOI.

## Critère T01

Vérifié par `backend/scripts/check_t01.py`, qui relit les fichiers exportés.

| Contrôle | Corpus pilote (100) | Test de pagination (300) |
|---|---|---|
| 100 % des années dans 2017–2025 | OK | OK |
| Aucun DOI en double | OK | OK |
| Statut d'accès pour chaque article | OK | OK |
| Aucun travail retiré retenu | OK | OK |
| Doublons détectés | 0 | 1 (même article déposé sous deux DOI par l'éditeur, détecté par titre + auteur + année) |

Tests automatisés : 50 tests réussis (filtres, dédoublonnage, statut d'accès, provenance, pagination, retries, timeouts, erreurs client, réponse vide, cache, clé API non stockée, budget, stockage, articles retirés).

## Limites connues

- **Biais de classement.** Les 100 premiers résultats par pertinence surreprésentent les articles de synthèse très cités (2021–2022). Ce corpus convient pour les fiches et la synthèse (J2–J3), pas pour mesurer des tendances. Les tendances (J4) utiliseront les comptages complets d'OpenAlex.
- **Statut `full_text` déclaratif.** Il indique qu'OpenAlex signale une version ouverte. Le téléchargement réel aura lieu en J2 ; les échecs passeront en `retrieval_failed`.
- **Couverture de la requête.** La recherche porte sur l'expression exacte « explainable AI / explainable artificial intelligence ». Les articles qui parlent d'interprétabilité sans ce terme (ex. « SHAP », « interpretable machine learning ») ne sont pas inclus. Élargir la requête est un choix à faire avant J3.
- **Variation dans le temps.** OpenAlex évolue chaque nuit : la même requête relancée plus tard peut donner d'autres résultats. La reproductibilité repose sur le corpus exporté, pas sur la requête.

## Décision demandée

Valider ce corpus comme corpus pilote et autoriser le passage au jalon J2 (extraction PDF, découpage, embeddings, Qdrant, RAG, fiches).
