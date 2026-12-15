# J3 : dernier essai, troisième corpus (GNN et découverte de médicaments), run 1

Règles : `docs/J3/J3_regles_corpus3.md`. Synthèse lancée le 2026-12-15 à 10 h 54 UTC (synthesis-v5), quota Groq à 98/100 pour les deux modèles (règle : au moins 95), terminée en 12 minutes. Ce lancement suit trois pannes techniques déclarées sans sortie. Sorties figées dans `data/synthesis/20261214T104545Z-706fe8/run1/`.

## Résultats calculés par le code

| | |
|---|---|
| Fiches | 30 ; 26 avec au moins une affirmation conservée |
| Thèmes | 8 |
| **Articles cités** | **23 sur 26** (condition 1 de T03 : **remplie**) |
| Phrases de synthèse | 21 |
| Apports d'articles | 10 |
| Lacunes | 6 |
| **Points partagés** | **0** |
| **Relations** | **0** |
| Phrases sans source ; identifiants inconnus | 0 ; aucun (condition 2 : **remplie**) |

Rejets principaux : 14 par le nouveau contrôle des nuances (v5), 14 par la relecture, 5 relations jugées compatibles, 2 points partagés soutenus par un seul article, 2 relations internes à un article.

## Contrôle 3 (indicatif : relevés produits avec une IA puis validés par le relecteur ; en aveugle)

Relevés : `docs/J3/J3_controle3_releves_corpus3.md`. **4 relevées, 0 retrouvée, 4 omises.** La synthèse ne garde ni point partagé ni relation : aucun accord ni aucune nuance ne peut y figurer.

## Contrôle 2 (décide de T03)

Grille : `data/audit/J3_fidelite_corpus3.md`, graine 101, 20 éléments (9 phrases de synthèse, 5 lacunes, 6 apports d'articles), verdicts automatiques masqués. Aucun point partagé ni relation à juger, puisqu'il n'y en a pas. À faire par le relecteur lui-même, sans IA.

## Constat déjà établi

Les contrôles plus stricts de synthesis-v5 ont supprimé tout ce qui relie deux articles (points partagés, relations). Même si le contrôle 2 atteint 18/20, la synthèse ne signale ni accord ni divergence entre articles : c'est une limite à écrire avec le verdict, comme au run 4 du pilote.
