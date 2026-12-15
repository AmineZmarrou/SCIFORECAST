# Documentation

État au 2026-12-15. Le point d'entrée général est le [README](../README.md) du dépôt.

## Rapports par jalon

| Jalon | Document | Statut |
|---|---|---|
| J1 collecte | [J1_rapport.md](J1_rapport.md) | validé (T01) |
| J2 fiches | [J2_rapport.md](J2_rapport.md) | validé (T02, audit humain 95 %) |
| J3 synthèse | [J3_rapport.md](J3_rapport.md) | clos, T03 non atteint (3 corpus, fidélité 17/20 au mieux) |
| J4 tendances, réseaux, scénarios | [J4_rapport.md](J4_rapport.md), [J4_relecture_scenarios.md](J4_relecture_scenarios.md) | fait ; hypothèses à relire par une personne |
| J5 tests historiques, preuves | [J5_rapport.md](J5_rapport.md), [J5_protocole_backtesting.md](J5_protocole_backtesting.md), [J5_controle_preuves.md](J5_controle_preuves.md) | T05 atteint ; contre-preuves non faites |
| J6 intégration | [J6_rapport.md](J6_rapport.md), [architecture_microservices.md](architecture_microservices.md) | fait (T06) |

[backlog.md](backlog.md) : état de chaque exigence (F01–F17, NF01–NF09).

## Détail de J3 (`J3/`)

Chaque évaluation suit le même ordre, visible dans l'historique Git : règles écrites avant le code, échantillon en aveugle tiré avant la synthèse, un seul lancement, puis contrôles.

| Évaluation | Règles | Run | Contrôle 2 (fidélité) | Contrôle 3 (omissions) |
|---|---|---|---|---|
| Pilote XAI, runs 1 à 4 | [regles_evaluation](J3/J3_regles_evaluation.md), [jeu_de_test](J3/J3_jeu_de_test.md) | [baseline_run1](J3/J3_baseline_run1.md), [run3](J3/J3_run3.md), [run4](J3/J3_run4.md) | [run3](J3/J3_controle2_run3.md), [run4](J3/J3_controle2_run4.md) | [run2-3](J3/J3_controle3_releves.md), [run4](J3/J3_controle3_releves_run4.md) |
| Corpus 2, federated learning | [regles_corpus2](J3/J3_regles_corpus2.md) | [corpus2_run1](J3/J3_corpus2_run1.md) | [corpus2](J3/J3_corpus2_controle2.md) | [relevés](J3/J3_controle3_releves_corpus2.md), [résultat](J3/J3_corpus2_controle3.md) |
| Corpus 3, GNN et médicaments (dernier essai) | [regles_corpus3](J3/J3_regles_corpus3.md) | [corpus3_run1](J3/J3_corpus3_run1.md) | [corpus3](J3/J3_corpus3_controle2.md) | [relevés](J3/J3_controle3_releves_corpus3.md) |

Les grilles remplies et les échantillons contiennent des extraits d'articles : ils restent dans `data/audit/`, hors Git.
