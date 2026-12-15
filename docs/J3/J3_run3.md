# J3 : run 3 (synthesis-v3, couverture)

Run lancé le 2026-12-12 selon l'amendement des règles (`docs/J3/J3_regles_evaluation.md`, commit `f698813`), avec le code du commit `c852c51`. Un seul lancement, sans panne technique (attentes de quota Groq normales). Sorties figées dans `data/synthesis/20261207T192859Z-f44a6e/run3/`.

Ce document ne donne que des comptes. Le contenu de la synthèse n'est pas décrit ici, pour ne pas fausser le contrôle 3 (en aveugle).

## Résultats calculés par le code

| | Run 2 (synthesis-v2) | Run 3 (synthesis-v3) |
|---|---|---|
| Thèmes | 7 | 8 |
| Articles présents dans un thème | — | 20 / 20 |
| **Articles cités** | **14 / 20** | **19 / 20** |
| Relations conservées | 4 nuances | 7 nuances, dont 2 entre thèmes |
| Phrases « apport d'article » (passe 8) | — | 2 écrites, 1 gardée, 1 rejetée par Qwen (« partial ») |

La seconde affectation (passe 7) n'a pas eu lieu : après la première affectation, chaque article avait déjà au moins une affirmation dans un thème retenu.

Article non cité : **W4311194505**. Une seule de ses 8 affirmations est rangée dans un thème. La phrase « apport de l'article » écrite pour lui a été jugée « partial » par le relecteur (attribution). Selon la règle, aucune nouvelle tentative n'a été faite.

## Décision selon les règles écrites avant le run

- Condition 1 de T03 (au moins 20 articles cités) : **non remplie (19/20)**.
- L'amendement exclut un run 4 pour la couverture. **T03 n'est donc pas atteint**, quels que soient les contrôles 2 et 3.
- La règle n'est pas assouplie après avoir vu le résultat. Accepter 19/20 serait un changement de seuil fait a posteriori.

## Contrôles humains restants

Ils restent utiles pour le rapport : ils mesurent la fidélité et les omissions de la synthèse, même si T03 n'est pas atteint.

1. **Contrôle 3 (en aveugle)** : `data/audit/J3_aveugle_sources.md`, à faire en premier, sans ouvrir la synthèse (onglet « Synthèse », rapport PDF, `synthesis.md`).
   - Le 2026-12-12, des captures de la page 4 du rapport PDF du run 2 (« Tensions entre thèmes ») ont été affichées dans la conversation. Elles montraient trois relations qui touchent des affirmations de l'échantillon : W2947686205 / W3123487819, W3036453007 / W4399433746, W4385059984 / W4386142022. Si le relecteur les a vues, ces trois paires seront rapportées comme « non aveugles ».
2. **Contrôle 2 (fidélité)** : `data/audit/J3_fidelite_run3.md`, graine 59, 20 éléments (9 phrases de synthèse, 4 lacunes, 3 points partagés, 4 relations), verdicts de Qwen masqués. La grille du run 2 (`J3_fidelite_run2.md`) n'entre plus dans la validation.
3. **Contrôle 1** : calculé (`data/audit/J3_controle1_run3.txt`), montré seulement après le commit des relevés du contrôle 3.
