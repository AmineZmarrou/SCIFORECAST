# J3 : rapport (synthèse multi-articles)

État au 2026-12-12. **T03 n'est pas atteint.** Les trois contrôles sont rapportés séparément, comme le prévoient les règles (`docs/J3_regles_evaluation.md`).

## Runs

| Run | Version | Articles cités | Statut |
|---|---|---|---|
| 1 | synthesis-v1 | 16/20 (selon la règle écrite) | base figée (`docs/J3_baseline_run1.md`) |
| 2 | synthesis-v2 | 14/20 | figé ; ne peut pas valider T03 |
| 3 | synthesis-v3 | **19/20** | figé (`docs/J3_run3.md`) ; évalué ci-dessous |

## Conditions de T03 (run 3)

1. Au moins 20 articles cités : **non (19/20)**. Il manque W4311194505 : sa phrase « apport de l'article » a été rejetée par Qwen.
2. Chaque thème cite ses sources : **oui** (contrôle du code ; toute phrase sans identifiant est rejetée).
3. Contrôle 2 à au moins 18/20 OUI : **non (12/20)**.

## Contrôle 1 : cas originaux (régression après deux séries de corrections)

Calculé par `scripts/eval_j3_cases.py`. Le système a été corrigé après avoir vu ces cas : ce n'est pas une mesure neutre.

| Cas | Run 1 | Run 3 |
|---|---|---|
| C1 (contradiction attendue) | manqué | partiel (trouvée, étiquetée nuance) |
| C2 (contradiction attendue) | partiel | partiel (étiquetée nuance) |
| C3 (contradiction attendue) | manqué | manqué |
| V1 (point partagé sans langage de consensus) | atteint | **manqué selon le script, atteint selon la règle écrite** |
| P1 (pas de fausse contradiction sur la maturité) | atteint | atteint |

Écart sur V1 : le script rejette toute phrase qui contient le mot « consensus ». Or la règle renvoie au filtre F12, qui autorise les formes niées. La phrase en cause est une lacune : « There is an absence of consensus on a formal definition… », que F12 accepte. Le script n'a pas été modifié après coup : les deux lectures sont données.

La seuil du validateur n'a pas changé (règle 4). Aucune contradiction n'est conservée au run 3 : le validateur rétrograde tout en nuance, ce qui explique C1 et C2 « partiel ».

## Contrôle 2 : fidélité (sortie vers sources)

Détail : `docs/J3_controle2_run3.md`. **12 OUI / 8 PARTIEL / 0 NON sur 20 (60 %)**, seuil 18 non atteint. Par type : synthèse 8/9, lacunes 2/4, points partagés 1/3, relations 1/4. Qwen avait jugé les 20 éléments soutenus.

## Contrôle 3 : omissions (sources vers sortie)

Relevés : `docs/J3_controle3_releves.md`, commités avant la comparaison. Comparaison : `scripts/eval_j3_control3.py`.

| Relation relevée | Run 3 |
|---|---|
| accord W2947686205#09 , W3036453007#08 | retrouvée (paire d'articles, affirmations différentes) |
| accord W3144635834#02 , W4288078256#02 | omise |
| nuance W3123487819#02 / W2995523160#06 | omise |
| nuance W3123487819#02 / W4399433746#02 | omise |
| nuance W4399433746#02 / W3036453007#01 | retrouvée, mêmes affirmations, étiquette nuance |

**5 relevées, 2 retrouvées, 3 omises.** Aucun écart d'étiquette sur les relations retrouvées. Le run 2 donne le même résultat (2/5).

## Réserves sur la validité des contrôles 2 et 3

- Le contrôle 3 **n'est pas aveugle**. Le relecteur a vu une relation de la grille du contrôle 2 avant de le finir, et des relations du run 2 avaient été affichées dans la conversation.
- Les contrôles 2 et 3 ont été faits **avec l'aide d'une IA**, et non par une personne seule. Les règles prévoient un relecteur humain. Ces résultats sont donc indicatifs. Ici ils concluent tous deux à un échec : la réserve ne change pas la conclusion, mais une validation future demandera une relecture humaine.

## Constats

- Le relecteur automatique (Qwen) laisse passer des changements d'attribution, de force et de portée : 8 des 20 éléments qu'il avait acceptés sont jugés partiels.
- Les points partagés et les relations sont les éléments les moins fidèles. Les phrases de synthèse simples sont fidèles (8/9).
- 3 des 5 relations relevées par le relecteur manquent.
