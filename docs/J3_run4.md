# J3 : run 4 (synthesis-v4, fidélité)

Run lancé le 2026-12-12 selon l'amendement (2) des règles, avec le code du commit `1d13b3b`. Un seul lancement, sans panne technique. Sorties figées dans `data/synthesis/20261207T192859Z-f44a6e/run4/`. Ce document ne donne que des comptes, pour ne pas fausser le contrôle 3.

## Résultats calculés par le code

| | Run 3 | Run 4 |
|---|---|---|
| Thèmes | 8 | 7 |
| **Articles cités** | 19 / 20 | **20 / 20** |
| Phrases de synthèse gardées | — | 19 |
| Points partagés gardés | — | 5 |
| Lacunes gardées | — | 11 |
| Apports d'articles gardés | 1 | 6 |
| **Relations gardées (nuances, contradictions)** | 7 | **0** |
| Éléments rejetés par la relecture (phrases) | — | 19, dont 5 par le second relecteur |

## Les relations ont toutes disparu

Aucune relation n'a été gardée :
- 11 relations proposées ont été écartées par la relecture : 10 jugées « compatibles » ou sans verdict par le validateur, et 1 dont l'explication a été rejetée ;
- 6 autres ont été rejetées par les contrôles du code, parce qu'elles citaient des identifiants hors du thème (3) ou opposaient un article à lui-même (3).

La nouvelle consigne (« pas de tension construite entre deux idées indépendantes ») et la relecture plus stricte ont donc supprimé toutes les divergences. C'est le défaut inverse du run 3.

Conséquences :
- La synthèse ne signale plus aucune divergence. L'objectif F10 (« divergences ») n'est pas rempli, et les cas C1 à C3 du contrôle 1 seront manqués.
- Les conditions écrites de T03 (20 articles cités, sources dans chaque thème, contrôle 2 à 18/20) ne comptent pas les relations. Selon la règle, un échec sur les contradictions connues est signalé comme une limite, sans empêcher la validation. Si T03 est atteint au run 4, cette limite sera rapportée en tête du rapport.

## Contrôles humains

1. **Contrôle 3** : `data/audit/J3_aveugle_sources_run4.md` (graine 67, 24 affirmations nouvelles, tirées avant le run 4). À faire en premier, **seul, sans IA**, sans ouvrir la synthèse.
2. **Contrôle 2** : `data/audit/J3_fidelite_run4.md` (graine 71, 20 éléments : 7 phrases de synthèse, 5 lacunes, 4 points partagés, 4 apports d'articles). La grille ne contient aucune relation, puisqu'il n'y en a pas. **Sans IA.**
3. **Contrôle 1** : calculé (`data/audit/J3_controle1_run4.txt`), montré après le commit des relevés du contrôle 3.

Pas de run 5 (règle de l'amendement 2).
