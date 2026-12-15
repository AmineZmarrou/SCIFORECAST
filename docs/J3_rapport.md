# J3 : rapport (synthèse multi-articles)

État au 2026-12-15. **J3 est clos : T03 n'est atteint sur aucun des trois corpus.** Le troisième corpus était le dernier essai prévu (`docs/J3/J3_regles_corpus3.md`) ; aucune autre version ni autre corpus ne sera évalué. Les contrôles sont rapportés séparément.

## Runs

| Run | Version | Articles cités | Fidélité (contrôle 2) | Relations gardées | Statut |
|---|---|---|---|---|---|
| 1 | synthesis-v1 | 16/20 | — | — | base figée (`docs/J3/J3_baseline_run1.md`) |
| 2 | synthesis-v2 | 14/20 | non évaluée | 4 | figé |
| 3 | synthesis-v3 | 19/20 | 12/20 | 7 | figé (`docs/J3/J3_run3.md`) |
| 4 | synthesis-v4 | **20/20** | **16/20** | **0** | figé (`docs/J3/J3_run4.md`), run final |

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

- Run 3 : 12 OUI / 8 PARTIEL / 0 NON (`docs/J3/J3_controle2_run3.md`).
- Run 4 : **16 OUI / 4 PARTIEL / 0 NON** (`docs/J3/J3_controle2_run4.md`). Les erreurs restantes sont des pertes de portée et de quantificateurs (n° 14, 15, 20) et un point partagé soutenu par un seul article (n° 9).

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

## Second corpus : federated learning (2026-12-14)

Règles écrites avant le run : `docs/J3/J3_regles_corpus2.md`. Code de synthèse inchangé depuis le run 4 du pilote. Session `20261212T115445Z-9a5dd8`, 30 fiches (non auditées), un seul lancement.

| Condition de T03 | Résultat |
|---|---|
| Au moins 20 articles cités | **oui : 20 sur 27** |
| Chaque thème cite ses sources | **oui** (code) |
| Contrôle 2 : au moins 18/20 OUI, sans IA | **non : 15/20** (5 PARTIEL, 0 NON), fait par le relecteur lui-même |

- **Contrôle 1** : non applicable (pas de contradictions connues écrites à l'avance pour ce corpus).
- **Contrôle 3** : 0 relation retrouvée sur 5 relevées ; relecture faite par IA, aveugle non garanti : indicatif (`docs/J3/J3_corpus2_controle3.md`).
- Détail du contrôle 2 : `docs/J3/J3_corpus2_controle2.md`.

**Ce que montrent les deux corpus.** Les défauts sont les mêmes :
1. Perte de précision : une condition, une valeur ou une nuance de l'affirmation disparaît (« proche de » devient « égal à », une valeur exacte devient une formulation générale, une possibilité devient une certitude). Aucun élément inventé sur ce corpus (0 NON).
2. Relations presque absentes : le filtre de fidélité en rejette la plupart ; sur ce corpus, 3 rejets sur 9 viennent d'erreurs de forme du rédacteur (texte de l'affirmation à la place de son identifiant).

La fidélité mesurée sans IA (75 %) est proche de celle du pilote au run 4 (80 %, relecture par IA). Les phrases simples, les lacunes et les apports d'articles sont fidèles ; les relations ne le sont pas (0/2).
## Troisième corpus (dernier essai) : GNN et découverte de médicaments (2026-12-15)

Règles écrites avant le code : `docs/J3/J3_regles_corpus3.md`. Code : synthesis-v5 (contrôle des nuances par le code, nouvelle demande des relations mal formées). Session `20261214T104545Z-706fe8`, 30 fiches (non auditées). Trois lancements arrêtés pour panne technique sans sortie (élément mal formé du LLM, quota Groq), puis un lancement complet.

| Condition de T03 | Résultat |
|---|---|
| Au moins 20 articles cités | **oui : 23 sur 26** |
| Chaque thème cite ses sources | **oui** (code) |
| Contrôle 2 : au moins 18/20 OUI | **non : 17/20** (2 PARTIEL, 1 NON), fait par le relecteur lui-même |

- Contrôle 1 : non applicable.
- Contrôle 3 : 0 relation retrouvée sur 4 ; relevés produits avec une IA puis validés par le relecteur : indicatif (`docs/J3/J3_corpus3_run1.md`).
- Détail du contrôle 2 : `docs/J3/J3_corpus3_controle2.md`.
- **La synthèse ne garde aucun point partagé ni aucune relation** : elle ne signale ni accord ni divergence entre articles.

## Bilan des trois corpus

| Corpus | Version | Articles cités | Fidélité (contrôle 2) | Relecture | Relations gardées |
|---|---|---|---|---|---|
| XAI (pilote), run 4 | v4 | 20/20 | 16/20 | IA | 0 |
| Federated learning | v4 | 20/27 | 15/20 | humaine | 2 |
| GNN et médicaments | v5 | 23/26 | **17/20** | humaine | 0 |

Ce que l'on sait :
1. La couverture est résolue depuis le run 4 (au moins 20 articles cités sur chaque corpus).
2. La fidélité progresse avec les corrections (15 puis 17 sur 20 en relecture humaine) mais reste sous le seuil de 18. Les erreurs restantes ajoutent ou retirent une précision (métrique, attribution, portée d'une lacune) ; aucun corpus n'a plus d'un NON.
3. **Le principal défaut non résolu est la détection des divergences** : chaque renforcement de la fidélité a supprimé les relations entre articles. T03 demande aussi que les contradictions connues soient signalées ; aucune version n'y parvient de façon fiable.
## Pistes pour une version future (hors J3)

Ces pistes ne seront pas essayées sur ce jeu de test, qui a déjà servi à quatre séries de corrections. Il faudra un nouveau corpus ou un nouveau jeu de test.
- Relations : séparer la détection (rappel) de la validation (précision), avec un seuil propre aux relations.
- Points partagés : vérifier par le code que chaque article cité a sa propre affirmation proche (similarité d'embeddings) de la proposition.
- Portée : faire vérifier par le relecteur la conservation du domaine (ex. cybersécurité) et des quantificateurs (« certains », « heuristiques »).
- Relecture humaine sans IA pour toute validation.
- Précision : vérifier par le code que les nombres et les valeurs de paramètres des affirmations citées se retrouvent dans la phrase (« global epoch = 2 », « ε »).
- Relations : rejeter et redemander une fois une relation mal formée (texte au lieu d'identifiant), au lieu de la perdre.