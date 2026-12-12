# Rapport du jalon J4 : tendances et prévision (partie quantitative)

Date : 2026-12-11, mise à jour le 2026-12-12. Statut : **partie quantitative (F13, F14) faite ; scénarios (F15) produits (section 7)**, avec des hypothèses à relire par une personne. T04 est atteint sur la forme (voir section 7).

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

## 4. Sous-thèmes et mots-clés (F13)

Commande : `python -m sciforecast.cli keywords` (sortie `data/trends/keywords.json`, coût environ 0,02 $). Pour chaque période (2018–2020, 2021–2022, 2023–2024, 2025), OpenAlex regroupe les travaux XAI par mot-clé et par sujet principal. L'indicateur est la **part** des travaux XAI de la période qui portent le mot-clé.

Deux précautions sont appliquées par le code :
- **Listes tronquées** : OpenAlex ne renvoie que les 200 premiers mots-clés. Un mot-clé absent d'une liste tronquée n'est pas à 0 : on lui attribue le plus petit compte renvoyé (borne haute). Les rapports de croissance et de recul sont calculés de façon à n'être jamais surestimés.
- **Petits effectifs** : la première période ne compte que 499 travaux. Un mot-clé absent au départ n'est dit « nouveau » que si, à part constante, il y aurait compté au moins 5 travaux. Sinon il est classé « indécidable ».

**Mots-clés en forte hausse** (part 2018–2020 -> 2025, rapport prudent) :

| Mot-clé | Parts par période | Rapport | Travaux en 2025 |
|---|---|---|---|
| SHAP | 4,8 % -> 11,6 % -> 18,7 % -> 23,8 % | ×5,0 | 2 240 |
| Grad-CAM | 1,0 % -> 3,4 % -> 4,6 % -> 6,6 % | ×6,6 | 625 |
| XGBoost | 1,8 % -> 3,8 % -> 5,0 % -> 6,1 % | ×3,4 | 576 |
| ensemble learning | 0,6 % -> 1,2 % -> 2,3 % -> 3,7 % | ×6,1 | 345 |
| large language models | absent -> absent -> 2,1 % -> 3,5 % | au moins ×5,9 | 332 |
| transformer models, vision transformer, generative AI, graph neural networks | absents en 2018–2020 | au moins ×3 à ×4 | 178 à 242 |

**En recul** : black-box models (8,4 % -> 2,3 %), trust in AI (8,2 % -> 3,3 %), deep neural network, Shapley value, model-agnostic explanation, explainability, human-AI interaction.

**Sujets d'application en hausse** : santé (« Artificial Intelligence in Healthcare » 1,0 % -> 4,3 % ; cancer, rétine, démence, tumeurs cérébrales), agriculture intelligente (0,2 % -> 2,3 %), finance (prévision boursière).

Lecture prudente :
- Le profil qui se dessine est un passage d'un discours général (« boîte noire », confiance, explicabilité) vers l'**application de méthodes précises** (SHAP, Grad-CAM) à des modèles et des domaines concrets (XGBoost, santé, agriculture), plus l'arrivée des LLM et des transformers.
- Les mots-clés OpenAlex sont attribués automatiquement et leur vocabulaire évolue : un mot « en recul » peut simplement avoir été remplacé par un synonyme. Ces tendances décrivent l'étiquetage d'OpenAlex, pas seulement l'activité des chercheurs.
- Les comptes ne sont pas indépendants : un travail porte plusieurs mots-clés.
- Ces résultats ne mesurent ni la qualité ni l'adoption des méthodes.

Les indicateurs de réseaux de citations et de collaboration (F13) ne sont pas encore traités.

## 5. Limites

- **Couverture de la source** : 2025 et 2026 présentent des ruptures. La normalisation par l'IA les atténue sans les supprimer.
- **Révision des données** : les comptes sont lus aujourd'hui. OpenAlex reclasse des travaux (sujets, types) au fil du temps ; la valeur de 2020 vue aujourd'hui n'est pas celle visible fin 2020. Les tests historiques de J5 en tiendront compte (fuite temporelle, F17).
- **Requête pilote** : seule l'expression « explainable AI / explainable artificial intelligence » est comptée. Les travaux sur l'interprétabilité qui n'emploient pas ce terme sont absents ; la part est une borne basse de l'activité réelle.
- **Rattachement disciplinaire** : la sous-discipline 1702 est le « sujet principal » attribué par OpenAlex à chaque travail ; un travail de XAI rattaché à la médecine n'est pas compté dans la part.
- **Indicateurs F13 non encore traités** : réseaux de citations et de collaboration.

## 6. Reste à faire pour J4

1. Relecture humaine des hypothèses des scénarios (section 7).
2. Indicateurs F13 complémentaires : réseaux de citations et de collaboration (sous-thèmes et mots-clés : faits, section 4).

## 7. Scénarios (F15)

Commande : `python -m sciforecast.cli scenarios`. Code : `backend/sciforecast/trends/scenarios.py`. Sortie : `data/trends/scenarios.json`, reprise dans le rapport PDF (section 5). Établis le 2026-12-12.

**Construction.** Les trois scénarios sont définis par le rythme de croissance annuel de la part après 2025 (2,64 %). Leurs bandes ne se chevauchent pas et couvrent toutes les valeurs : une mesure future confirme un seul scénario et réfute les deux autres. Aucune probabilité n'est attribuée.

| Scénario | Croissance annuelle de la part | Part 2026 | Part 2027 | Modèles de J4 dans la bande (2027) |
|---|---|---|---|---|
| Haut : le rythme récent continue | ≥ ×1,27 | > 3,36 % | > 4,26 % | log_linear (6,0 %), holt_damped (5,2 %) |
| Central : la croissance ralentit | entre ×1,0 et ×1,27 | ]2,64 % ; 3,36 %] | ]2,64 % ; 4,26 %] | drift (3,4 %) |
| Bas : la part stagne ou recule | ≤ ×1,0 | ≤ 2,64 % | ≤ 2,64 % | naive (2,6 %) |

Le seuil ×1,27 est la plus faible croissance annuelle observée depuis 2022 (×1,38, ×1,27, ×1,29, ×1,48). Il a été choisi d'après l'historique, avant toute mesure future.

**Vérification.** La part 2026 sera vérifiée le 2027-07-01, la part 2027 le 2028-07-01, en relançant `trends` puis `scenarios`. Une part provisoire de 2026 (2,18 % à ce jour) n'est pas probante : l'année est en cours d'indexation.

**Hypothèses et preuves.** Chaque scénario a 3 hypothèses, au moins 4 preuves et 2 indicateurs observables. Les preuves sont des affirmations des fiches validées (fiche-v5), dont le code vérifie l'existence, et des mesures de J4 et J5. La synthèse de J3 n'est pas utilisée : elle n'est pas validée. Le détail est dans le rapport PDF.

**Lecture.**
- Le modèle retenu en J4 (holt_damped) place 2027 dans le scénario haut. Le meilleur modèle aux tests de J5 (drift) le place dans le central. Les deux modèles ne sont donc pas d'accord.
- Aux tests de J5, toutes les méthodes sauf log_linear et holt_damped ont sous-estimé la croissance : c'est un argument pour le scénario haut, à lire avec la rupture de couverture de 2025.

**Critère T04.**
- Comptages reproductibles : oui (J4, sections 1 à 4).
- Au moins 3 scénarios avec hypothèses, preuves et indicateurs : oui.
- Pas de probabilité non justifiée : oui (aucune probabilité ; le code refuse les formulations de probabilité).
- Réserve : les hypothèses ont été rédigées par l'assistant et n'ont pas été relues par une personne. Une preuve qui est une opinion ou une prévision d'auteurs est marquée comme telle.
