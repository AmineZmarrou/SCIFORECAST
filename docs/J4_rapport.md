# Rapport du jalon J4 : tendances et prévision (partie quantitative)

Date : 2026-12-11. Statut : **partie quantitative (F13, F14) faite ; scénarios (F15) en attente de la validation de J3** (ils s'appuient sur la synthèse). T04 n'est donc pas encore évaluable.

Commande : `python -m sciforecast.cli trends` (4 requêtes OpenAlex groupées, coût 0,0022 $ sur le quota gratuit). Sortie : `data/trends/trends.json`.

## 1. Indicateur retenu : la part de la XAI dans l'IA

Les comptes bruts ne sont pas utilisables pour prévoir : la couverture d'OpenAlex a changé. Le total de ses travaux (toutes disciplines, mêmes filtres) augmente de **+16 % en 2025** et de **+18 % en 2026**, contre 1 à 8 % par an avant. Les publications XAI brutes passent de 3 709 à 9 411 entre 2024 et 2025 (×2,5) ; une partie de ce saut vient de l'indexation, pas de l'activité scientifique.

L'indicateur est donc la **part** : travaux XAI rattachés à la sous-discipline « Artificial Intelligence » (OpenAlex 1702), divisés par tous les travaux de cette sous-discipline. Un changement de couverture touche le numérateur et le dénominateur.

| Année | XAI (tous domaines) | XAI dans l'IA | IA | Part | Total OpenAlex | Remarque |
|---|---|---|---|---|---|---|
| 2017 | 9 | 6 | 25 504 | 0,02 % | +1 % | |
| 2018 | 46 | 39 | 30 806 | 0,13 % | +4 % | début de la série modélisée |
| 2019 | 129 | 89 | 37 290 | 0,24 % | +7 % | |
| 2020 | 324 | 207 | 43 112 | 0,48 % | +8 % | |
| 2021 | 696 | 382 | 48 191 | 0,79 % | +2 % | |
| 2022 | 1 116 | 557 | 51 103 | 1,09 % | −1 % | |
| 2023 | 1 945 | 837 | 60 672 | 1,38 % | +6 % | |
| 2024 | 3 709 | 1 399 | 78 575 | 1,78 % | +10 % | |
| 2025 | 9 411 | 2 871 | 108 621 | 2,64 % | +16 % | **rupture de couverture probable** |
| 2026 | 16 408 | 4 277 | 195 946 | 2,18 % | +18 % | **incomplète** (exclue), rupture |

Les années avant 2018 comptent moins de 20 travaux XAI dans l'IA : elles sont exclues des modèles (trop peu de données pour une part fiable).

**La part progresse de façon régulière** de 0,13 % (2018) à 1,78 % (2024), puis 2,64 % en 2025. Même normalisée, 2025 reste à interpréter avec prudence : rien ne garantit que les travaux nouvellement indexés aient la même proportion de XAI.

## 2. Modèles comparés à la baseline (F14)

Évaluation à origine glissante : à chaque date de coupure (2022, 2023, 2024), seules les années jusqu'à la coupure sont utilisées, puis les 2 années suivantes sont prévues et comparées aux valeurs observées.

| Modèle | Erreur absolue moyenne (points de part) | Erreur relative moyenne | Bat la baseline |
|---|---|---|---|
| Holt amorti (sur le log) | 0,35 | 16,5 % | oui |
| Marche aléatoire avec dérive | 0,35 | 15,0 % | oui |
| **Baseline : dernière valeur** | 0,70 | 32,5 % | — |
| Tendance exponentielle (5 ans) | 0,93 | 50,5 % | **non** |

Erreurs en points de pourcentage de part (×100). n = 5 prévisions par modèle.

- **Deux modèles simples divisent l'erreur de la baseline par deux.** La tendance exponentielle fait pire que la baseline : la croissance ralentit, l'extrapoler exponentiellement surestime.
- **Sensibilité à la rupture de 2025** (`scripts/trends_sensitivity.py`) : sans 2025, les deux mêmes modèles battent toujours la baseline (dérive : 7,9 % d'erreur, Holt : 15,2 %, baseline : 27,4 %). Le résultat « une tendance amortie fait mieux que la baseline » tient ; **le classement entre dérive et Holt, lui, dépend de 2025** et ne doit pas être surinterprété.
- **Taille d'échantillon** : 5 prévisions (3 sans 2025). C'est trop peu pour affirmer qu'un modèle est meilleur en général. Les tests historiques de J5 (coupures 2020, 2021, 2022, F17) élargiront l'évaluation.

## 3. Prévision

Modèle retenu par la règle (meilleure erreur parmi ceux qui battent la baseline) : Holt amorti.

| Année | Part prévue | Intervalle empirique 80 % | Baseline (dernière valeur) |
|---|---|---|---|
| 2026 | 3,8 % | 3,4 % à 4,3 % | 2,6 % |
| 2027 | 5,2 % | 4,3 % à 6,3 % | 2,6 % |

- L'intervalle vient des erreurs passées du même modèle à même horizon (quantiles empiriques, 80 %). Il repose sur 3 erreurs à 1 an et 2 à 2 ans : **il est indicatif, pas calibré**. Aucune probabilité n'est annoncée au-delà (F15).
- La part partielle observée pour 2026 (2,18 % au 11 décembre, année incomplète et en pleine rupture de couverture) est **sous** l'intervalle prévu. Elle ne permet pas de conclure : l'indexation de 2026 n'est pas terminée et sa composition peut changer. Ce sera un premier point de contrôle de la prévision.
- Ce que mesure l'indicateur : l'activité de publication sur la XAI au sein de la recherche en IA indexée par OpenAlex. **Pas l'adoption industrielle, ni la qualité, ni une causalité** (limite fondamentale du cahier des charges, page 9).

## 4. Limites

- **Couverture de la source** : 2025 et 2026 présentent des ruptures. La normalisation par l'IA les atténue sans les supprimer.
- **Révision des données** : les comptes sont lus aujourd'hui. OpenAlex reclasse des travaux (sujets, types) au fil du temps ; la valeur de 2020 vue aujourd'hui n'est pas celle visible fin 2020. Les tests historiques de J5 en tiendront compte (fuite temporelle, F17).
- **Requête pilote** : seule l'expression « explainable AI / explainable artificial intelligence » est comptée. Les travaux sur l'interprétabilité qui n'emploient pas ce terme sont absents ; la part est une borne basse de l'activité réelle.
- **Rattachement disciplinaire** : la sous-discipline 1702 est le « sujet principal » attribué par OpenAlex à chaque travail ; un travail de XAI rattaché à la médecine n'est pas compté dans la part.
- **Indicateurs F13 non encore traités** : mots-clés émergents, réseaux de citations et de collaboration.

## 5. Reste à faire pour J4

1. Scénarios optimiste, central et pessimiste (F15), datés et réfutables, à partir de la synthèse J3 validée et de cette prévision, avec hypothèses, preuves, indicateurs observables et sans probabilité numérique.
2. Indicateurs F13 complémentaires : évolution des sous-thèmes et mots-clés.
3. Critère T04 : comptages reproductibles (fait), au moins trois scénarios avec hypothèses, preuves et indicateurs, pas de probabilité non justifiée.
