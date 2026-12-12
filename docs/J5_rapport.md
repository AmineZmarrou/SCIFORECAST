# J5 : tests historiques de la prévision (F17, T05)

Date : 2026-12-12. Protocole écrit avant le calcul : `docs/J5_protocole_backtesting.md` (commit `68cfabe`). Commande : `python -m sciforecast.cli backtest`. Résultats : `data/trends/backtest_j5.json`.

Indicateur : part annuelle des travaux XAI dans l'IA (`xai_in_ai / ai`, série de J4), années 2018 à 2025.

## Résumé

- **T05 est atteint selon le protocole** : 3 fenêtres évaluées sous le garde-fou (coupures 2022, 2023, 2024), comparaison à la baseline sur les mêmes cibles, toutes les erreurs documentées.
- **F17 n'est rempli qu'en partie.** Sur les coupures imposées (2020, 2021, 2022), seule 2022 est prévisible. À fin 2020 et fin 2021, il n'y a que 3 et 4 années d'historique, sous le minimum de 5 années fixé par F14.
- La procédure de J4 a une erreur moyenne de **23,9 %** sur 5 prévisions, contre **32,5 %** pour la baseline. Le modèle fixe `drift` fait mieux (15,0 %).
- Avec seulement 5 prévisions, ces écarts ne permettent aucune conclusion générale.

## Fenêtres officielles (garde-fou de 5 ans)

| Coupure | Choix de la procédure (avec les seules données ≤ coupure) | Cible | Prévu | Observé | Erreur | Baseline : erreur |
|---|---|---|---|---|---|---|
| 2020 | non prévisible (3 ans d'historique) | — | — | — | — | — |
| 2021 | non prévisible (4 ans d'historique) | — | — | — | — | — |
| 2022 | baseline (aucun test interne possible) | 2023 | 1,09 % | 1,38 % | 21 % | 21 % |
| 2022 | | 2024 | 1,09 % | 1,78 % | 39 % | 39 % |
| 2023 | drift (bat la baseline sur 1 test interne) | 2024 | 1,63 % | 1,78 % | 8 % | 23 % |
| 2023 | | 2025* | 1,88 % | 2,64 % | 29 % | 48 % |
| 2024 | drift (bat la baseline sur 2 tests internes) | 2025* | 2,06 % | 2,64 % | 22 % | 33 % |

\* 2025 : rupture de couverture de la source (+16 % de travaux indexés), signalée en J4.

| Méthode | Prévisions | Erreur relative moyenne | Sans les cibles 2025 (3 prévisions) |
|---|---|---|---|
| Procédure J4 | 5 | 23,9 % | 22,7 % |
| Baseline (naive) | 5 | 32,5 % | 27,4 % |
| drift (fixe) | 5 | 15,0 % | 7,9 % |
| holt_damped (fixe) | 5 | 16,5 % | 15,2 % |
| log_linear (fixe) | 5 | 50,5 % | 69,1 % |

La procédure, la baseline et `drift` **sous-estiment** la croissance à chaque prévision (5 sur 5). `log_linear` surestime 4 fois sur 5, et `holt_damped` sous-estime 3 fois et surestime 2 fois.

## Intervalles d'incertitude

Une seule prévision officielle a un intervalle (coupure 2024, cible 2025), car il faut au moins 2 erreurs passées au même horizon. L'intervalle de la procédure, [2,14 % ; 2,23 %], **ne contient pas** la valeur observée (2,64 %). Il est décalé vers le haut parce que les prévisions passées sous-estimaient, mais il repose sur 2 erreurs seulement : il est beaucoup trop étroit.

Conséquence pour J4 : l'intervalle annoncé pour 2026-2027 (3 erreurs à 1 an, 2 à 2 ans) est lui aussi trop étroit. Il doit être lu comme une indication, sans valeur de couverture. Le rapport J4 le disait déjà (« indicatif, non calibré ») ; ce test le confirme.

## Essai exploratoire sous le garde-fou (hors T05)

Avec 3 années minimum, les coupures 2020 et 2021 deviennent prévisibles :

| Méthode | Prévisions | Erreur relative moyenne |
|---|---|---|
| Procédure | 4 | **61,3 %** |
| Baseline | 4 | 41,3 % |
| drift (fixe) | 4 | 14,5 % |

À fin 2021, la procédure choisit `log_linear` sur **une seule** prévision interne, puis prévoit 2,87 % pour 2023 (observé : 1,38 %, erreur de 108 %). Choisir un modèle sur un historique aussi court fait pire que la baseline. Cet essai justifie le garde-fou de F14.

## Limites

- **Peu de prévisions** : 5 officielles, dont 2 dans l'année de rupture de couverture.
- **Fenêtres déjà vues** : les coupures 2023 et 2024 sont celles qui ont servi au choix du modèle en J4. Seule la coupure 2022 était nouvelle, et la procédure y garde la baseline. Le bon résultat de `drift` était connu avant ce protocole.
- **Fuite temporelle** : les comptes sont ceux visibles aujourd'hui, pas ceux visibles à chaque coupure. Les erreurs réelles auraient probablement été plus grandes.
- **Croissance accélérée** : sur 2018-2025, la part de la XAI a toujours augmenté plus vite que prévu. Rien ne dit que cela continuera ; c'est l'objet des scénarios (F15).

## Ce qui reste de J5

- **F16, contrôle des preuves** : en partie fait (citations vérifiées dans le texte en J2, articles rétractés signalés dans la collecte et le rapport). Il reste à vérifier que chaque référence existe (DOI résolu) et à chercher des contre-preuves.
- **Workflow LangGraph (V2)** : non commencé.
