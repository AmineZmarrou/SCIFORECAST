# J3 corpus 2 : contrôle 3 (omissions), résultat

Relevés : `docs/J3/J3_controle3_releves_corpus2.md` (commités avant la comparaison, `3131a3f`). Comparaison : `python scripts/eval_j3_control3.py corpus2`. **Relecture faite par IA, aveugle non garanti : résultat indicatif.**

## Résultat

| Relation relevée | Synthèse run 1 |
|---|---|
| accord W2978648093#05 , W4389990166#02 | omise |
| accord W3111919937#08 , W3140753276#06 | omise |
| nuance W2978648093#05 / W3016632787#03 | omise |
| nuance W3016560828#02 / W4389990166#02 | omise |
| nuance W3106378891#01 / W4389990166#02 | omise |

**5 relevées, 0 retrouvée, 5 omises.** Sur le pilote (run 4), 2 sur 5 étaient retrouvées.

## Pourquoi (diagnostic, après l'enregistrement des relevés)

- Les 7 articles concernés sont tous cités par la synthèse : l'omission ne vient pas de la couverture.
- Les deux affirmations de la nuance W2978648093#05 / W3016632787#03 sont dans le même thème (« Differential privacy vs model performance »), mais la synthèse ne les met ni dans un point partagé ni dans une relation.
- Une affirmation (W3111919937#08) n'est rangée dans aucun thème.
- **9 relations proposées par le rédacteur ont été rejetées** : 3 pour des erreurs de forme (identifiant remplacé par le texte de l'affirmation, ou affirmation hors du thème), 3 parce qu'elles opposaient un article à lui-même, 3 jugées « compatibles » par le validateur, 1 dont l'explication ajoutait un compromis. 2 relations sont gardées, aucune ne correspond aux relevés.

Constat : le filtre de fidélité de synthesis-v4 rejette la plupart des relations, comme sur le pilote au run 4. Les erreurs de forme (le rédacteur écrit le texte au lieu de l'identifiant) sont une cause réparable, à corriger dans une version future évaluée sur un autre corpus : le code reste figé pour ce run.
