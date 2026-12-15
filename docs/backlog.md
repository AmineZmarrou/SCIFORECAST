# Backlog SciForecast AI

Priorités : **P0** indispensable, **P1** important, **P2** optionnel.
Statuts : À faire, En cours, Fait (code + tests), Validé (démontré au jalon).

## Exigences fonctionnelles

| ID | Exigence | Prio | Jalon | Statut | Remarque |
|---|---|---|---|---|---|
| F01 | Filtres stricts (années, critères), requête et date de collecte conservées | P0 | J1 | Fait | Contrôle côté client en plus du filtre OpenAlex |
| F02 | Dédoublonnage DOI / identifiant / titre-auteur-année ; prépublication ≠ version publiée | P0 | J1 | Fait | 1 vrai doublon détecté sur 400 enregistrements réels (même article, deux DOI) |
| F03 | Statut d'accès : texte intégral, résumé seul, métadonnées seules, échec | P0 | J1 | Fait | `retrieval_failed` sera utilisé au téléchargement (J2) |
| F04 | Liens d'origine, licence, provenance, rétractation | P0 | J1 | Fait | Travaux retirés demandés (include_pulled) puis exclus avec leurs notices |
| F05 | Pagination, quotas, erreurs, retries, cache, résultats partiels | P0 | J1 | Fait | Budget par session ajouté (NF05) |
| F06 | Extraction PDF (PyMuPDF / Docling), GROBID en extension | P0 | J2 | Fait | PyMuPDF ; 60 PDF sur 85 ouverts récupérés |
| F07 | Index des fragments, recherche hybride | P0 | J2 | Fait | Qdrant local, bge-small + BM25, fusion RRF ; 4 909 fragments |
| F08 | Fiche structurée par LLM, « non disponible » si absent | P0 | J2 | Fait | 20 fiches, Groq gpt-oss-120b |
| F09 | Citations des passages ; résultat / opinion / prédiction séparés | P0 | J2 | Validé | T02 atteint : 95 % (fiche-v4, audit humain) ; types justes 65 %, à améliorer |
| F10 | Thèmes avec sources, divergences, comparabilité | P0 | J3 | Partiel | Thèmes sourcés oui ; divergences non fiables (docs/J3_rapport.md) |
| F11 | Liens entre concepts typés et sourcés | P1 | J3 | À faire | |
| F12 | Majorité d'articles ≠ consensus | P0 | J3 | Fait | Filtre du langage de consensus (négations permises), docs/J3/J3_regles_evaluation.md |
| F13 | Indicateurs temporels normalisés, années incomplètes signalées | P0 | J4 | Fait | Part normalisée, années incomplètes, ruptures de couverture, mots-clés, réseaux de citations et de collaboration (commande networks) |
| F14 | Modèles comparés à une baseline, pas d'extrapolation sans historique | P0 | J4 | Fait | Baseline naive, modèle retenu seulement s'il la bat, garde-fou de 5 ans (J4, J5) |
| F15 | Scénarios datés, traçables, falsifiables | P0 | J4 | Fait | 3 scénarios à bandes disjointes ; hypothèses à relire (docs/J4_rapport.md §7) |
| F16 | Vérification des références, du soutien textuel, des rétractations | P0 | J5 | Partiel | références, rétractations, soutien faits ; contre-preuves non (docs/J5_controle_preuves.md) |
| F17 | Backtesting avec coupures 2020, 2021, 2022 | P0 | J5 | Partiel | 2022 évaluée ; 2020 et 2021 sous le garde-fou F14 ; T05 atteint avec 2022-2024 (docs/J5_rapport.md) |

## Exigences non fonctionnelles

| ID | Exigence | Prio | Statut | Remarque |
|---|---|---|---|---|
| NF01 | Sécurité : clés hors dépôt, validation des entrées | P0 | En cours | `.env` ignoré par Git ; clé API masquée dans les journaux ; variable de base préfixée `SCIFORECAST_` |
| NF02 | Respect des droits et licences | P0 | En cours | Aucun contournement ; seules les versions ouvertes signalées seront téléchargées |
| NF03 | Robustesse : timeouts, retries bornés, cache, états partiels | P0 | En cours | Fait pour la collecte |
| NF04 | Provenance obligatoire, pas de citation inventée | P0 | Fait | Citations vérifiées par le code, relecture indépendante, attribution contrôlée |
| NF05 | Performance et budget par session | P1 | En cours | Plafond `MAX_COST_USD_PER_SESSION` (0,05 $ par défaut) |
| NF06 | Maintenabilité : modules, configuration centralisée, tests, docs | P1 | En cours | |
| NF07 | Reproductibilité : versions, paramètres, horodatage | P0 | En cours | Session, filtre exact et date enregistrés |
| NF08 | Sécurité IA : textes externes non fiables | P0 | En cours | Fragments balisés comme données non fiables ; aucun outil exposé au LLM |
| NF09 | UX : filtres clairs, erreurs explicites, export lisible | P1 | À faire | J6 |

## Décisions

| Date | Décision |
|---|---|
| 2026-12-07 | Sujet pilote : IA explicable (XAI), 2017–2025, articles / prépublications / revues en anglais |
| 2026-12-07 | Coupures de backtesting : 31/12/2020, 31/12/2021, 31/12/2022 |
| 2026-12-07 | Budget API par session : 0,05 $ par défaut (à confirmer) |
| 2026-12-07 | Corpus pilote : session 20261207T192859Z-f44a6e, 100 articles (voir docs/J1_rapport.md) |
| 2026-12-07 | Budget : 0 $ de dépense. Uniquement des outils gratuits et open source. OpenAlex : clé gratuite sans crédit prépayé ni carte ; le plafond de 0,05 $ par session reste un garde-fou à l'intérieur du quota gratuit de 1 $/jour |
| 2026-12-07 | LLM : local via Ollama (MIT), modèle qwen3:4b (Apache 2.0). Repli : qwen3:1.7b (Apache 2.0) si la machine est trop lente. Aucune API payante |
| 2026-12-07 | Machine réelle : 7,4 Go de RAM, GPU AMD Radeon intégré, pas de GPU NVIDIA (différent du Dell G15 du cahier des charges) : le LLM tournera sur CPU |
| 2026-12-07 | LLM retenu pour J2 : Groq (offre gratuite), openai/gpt-oss-120b (Apache 2.0) ; Ollama reste possible via LLM_BASE_URL |
| 2026-12-09 | J2 validé : T02 atteint avec fiche-v4 (38/40, 95 %). Prochaines améliorations : complétude des fiches et typage |
| 2026-12-09 | Passe de complétude fiche-v5 : 73 -> 149 affirmations, audit de contrôle 20/20 ; fiche-v5 devient la version de référence pour J3 |
| 2026-12-11 | J6 commencé : API FastAPI (jeton, validation, annulation), image Docker non privilégiée, port 8077 (8000 occupé sur ce poste), profils de sujet paramétrables |
