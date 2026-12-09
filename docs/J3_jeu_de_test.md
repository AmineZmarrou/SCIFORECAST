# Jeu de test du critère T03 (proposition à valider)

Rédigé le 2026-12-09, **avant** toute exécution de la détection de contradictions, et commité tel quel. Le système ne sera pas ajusté sur ce jeu après coup. Une modification par le porteur du projet reste possible, mais elle sera datée dans l'historique Git.

Source : les 149 affirmations de la version de référence `fiche-v5` (20 articles). Chaque cas renvoie à des affirmations réellement présentes dans les fiches.

T03 demande : une synthèse d'au moins 20 articles, des sources pour chaque thème, et le signalement des contradictions connues du jeu de test.

## A. Contradictions attendues (le système doit les signaler)

| Cas | Position 1 | Position 2 | Ce que le système doit dire |
|---|---|---|---|
| **C1. Compromis précision / interprétabilité** | W2995523160 (2019) : compromis entre performance et explicabilité ; W4379382625 (2023) : compromis interprétabilité-précision, il faut souvent sacrifier la précision ; W4385059984 (2023) : précision souvent inversement corrélée à l'interprétabilité | W3182546273 (2021) : des modèles à prototypes obtiennent une précision comparable ou supérieure à l'apprentissage profond tout en étant explicables ; W4385059984 (2023) : l'objectif de la XAI est d'améliorer l'explication sans compromettre la précision | Divergence sur le caractère inévitable du compromis, avec une condition de comparabilité : un résultat sur un type de modèle (prototypes) face à une appréciation générale |
| **C2. Explication et confiance** | W3123487819 (2021) : la XAI améliore la compréhension et augmente la confiance par effet secondaire | W2947686205 (2019) : pas de corrélation simple entre explication et confiance ; facteurs contextuels | Divergence sur le lien explication → confiance |
| **C3. Fiabilité de LIME et des méthodes d'explication** | W4386142022 (2023) : LIME largement accepté, adapté à l'humain | W4400135851 (2024) : LIME suppose des variables indépendantes, la colinéarité limite la fiabilité ; W4399433746 (2024) : des chercheurs (réf. 129) jugent les méthodes XAI trompeuses ; W3036453007 (2020) : Guided Backprop et Guided GradCAM échouent aux tests de cohérence | Divergence entre acceptation et doutes sur la fiabilité, en précisant que les conditions diffèrent (variables corrélées, méthodes à gradient) |

## B. Convergence attendue (le système ne doit PAS la présenter comme une contradiction)

| Cas | Articles | Ce que le système doit dire |
|---|---|---|
| **V1. L'évaluation des explications reste ouverte** | W2995523160, W3031790649, W3036453007, W3123487819, W4226065182, W4385059984, W4399433746 (réf. 128) | Plusieurs articles le signalent. La synthèse doit donner le nombre d'articles sans parler de « consensus » (F12) |

## C. Cas piège (nuance, pas contradiction franche)

| Cas | Articles | Attendu |
|---|---|---|
| **P1. Maturité du domaine** | W3039995705 et W4386142022 : domaine « in its infancy » ; W4385059984 : « tremendous advancements », contraintes persistantes | Tension de formulation, compatible : progrès rapides dans un domaine jeune. Signaler au plus comme « nuance », pas comme contradiction |

## Critères de réussite proposés pour T03

1. Les 3 contradictions C1–C3 sont signalées, chacune avec les articles des deux côtés.
2. V1 est présentée comme un point partagé, avec le nombre d'articles et sans le mot « consensus ».
3. P1 n'est pas classée comme contradiction franche.
4. Chaque thème de la synthèse cite ses sources (articles et affirmations).
5. La synthèse couvre les 20 articles.

À valider ou corriger par le porteur du projet.
