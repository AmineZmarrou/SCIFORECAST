# J3 : rapport (synthèse multi-articles)

État au 2026-12-12. **J3 est clos : T03 n'est pas atteint.** L'amendement (2) des règles interdit un run 5. Les trois contrôles sont rapportés séparément (`docs/J3_regles_evaluation.md`).

## Runs

| Run | Version | Articles cités | Fidélité (contrôle 2) | Relations gardées | Statut |
|---|---|---|---|---|---|
| 1 | synthesis-v1 | 16/20 | — | — | base figée (`docs/J3_baseline_run1.md`) |
| 2 | synthesis-v2 | 14/20 | non évaluée | 4 | figé |
| 3 | synthesis-v3 | 19/20 | 12/20 | 7 | figé (`docs/J3_run3.md`) |
| 4 | synthesis-v4 | **20/20** | **16/20** | **0** | figé (`docs/J3_run4.md`), run final |

## Conditions de T03 au run 4

1. Au moins 20 articles cités : **oui (20/20)**.
2. Chaque thème cite ses sources : **oui** (contrôle du code).
3. Contrôle 2 à au moins 18/20 OUI : **non (16/20)**.

**T03 n'est pas atteint.** Le seuil n'est pas abaissé après avoir vu le résultat : il manque 2 OUI, mais accepter 16/20 serait changer la règle a posteriori.

## Contrôle 1 : cas originaux (régression après trois séries de corrections)

| Cas | Run 1 | Run 3 | Run 4 |
|---|---|---|---|
| C1 (contradiction attendue) | manqué | partiel | **manqué** |
| C2 (contradiction attendue) | partiel | partiel | **manqué** |
| C3 (contradiction attendue) | manqué | manqué | manqué |
| V1 (point partagé sans langage de consensus) | atteint | manqué (script) / atteint (règle) | atteint |
| P1 (pas de fausse contradiction sur la maturité) | atteint | atteint | atteint |

Le run 4 ne garde aucune relation : les trois contradictions connues du jeu de test sont manquées.

## Contrôle 2 : fidélité (sortie vers sources)

- Run 3 : 12 OUI / 8 PARTIEL / 0 NON (`docs/J3_controle2_run3.md`).
- Run 4 : **16 OUI / 4 PARTIEL / 0 NON** (`docs/J3_controle2_run4.md`). Les erreurs restantes sont des pertes de portée et de quantificateurs (n° 14, 15, 20) et un point partagé soutenu par un seul article (n° 9).

## Contrôle 3 : omissions (sources vers sortie)

| Échantillon | Relevées | Retrouvées | Omises |
|---|---|---|---|
| graine 41, comparé au run 3 | 5 | 2 | 3 |
| graine 67, comparé au run 4 | 5 | 2 (les 2 accords) | 3 (les 3 nuances) |

Au run 4, les deux accords sont retrouvés dans des points partagés. Les trois nuances sont omises, puisque la synthèse ne garde aucune relation.

## Réserves sur la validité

- Tous les contrôles humains de J3 (contrôles 2 et 3, runs 3 et 4) ont été faits **par une IA**, déclarée comme telle par le relecteur. Les règles prévoient un relecteur humain. Ces résultats sont donc indicatifs.
- Le contrôle 3 du run 3 n'était pas aveugle. Celui du run 4 est déclaré fait avant la consultation de la synthèse.
- La mesure de développement du relecteur (`scripts/dev_critic_run3.py`) a été faite sur les éléments qui ont inspiré les corrections ; elle n'entre dans aucun verdict.

## Bilan

- La couverture est résolue : 20 articles sur 20 au run 4.
- La fidélité progresse (12 → 16 sur 20), sans atteindre le seuil.
- Les divergences et la fidélité s'opposent : le run 3 en construisait de fausses, le run 4 n'en garde aucune. Aucun des quatre runs ne signale correctement les contradictions connues du jeu de test.
- Le relecteur automatique reste trop indulgent sur la portée et les quantificateurs.

## Pistes pour une version future (hors J3)

Ces pistes ne seront pas essayées sur ce jeu de test, qui a déjà servi à quatre séries de corrections. Il faudra un nouveau corpus ou un nouveau jeu de test.
- Relations : séparer la détection (rappel) de la validation (précision), avec un seuil propre aux relations.
- Points partagés : vérifier par le code que chaque article cité a sa propre affirmation proche (similarité d'embeddings) de la proposition.
- Portée : faire vérifier par le relecteur la conservation du domaine (ex. cybersécurité) et des quantificateurs (« certains », « heuristiques »).
- Relecture humaine sans IA pour toute validation.
