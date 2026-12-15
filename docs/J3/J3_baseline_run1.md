# J3 : base de référence figée (run 1)

Figé le 2026-12-09, **avant toute correction de la chaîne de synthèse**. Ce document n'est plus modifié.

| Élément | Valeur |
|---|---|
| Jeu de test | `docs/J3/J3_jeu_de_test.md`, commit `a846580` (2026-12-09 21:04 UTC), écrit avant toute exécution |
| Code de la chaîne | commit `15e014d`, `synthesis-v1` |
| Fiches | `fiche-v5` (149 affirmations, 20 articles) |
| Modèles | rédaction `openai/gpt-oss-120b`, validation `qwen/qwen3.8-27b` (Groq) |
| Sortie figée | `data/synthesis/20261207T192859Z-f44a6e/run1-baseline/` : `synthesis.json` (SHA-256 `5883157870533775…`), `synthesis.md` (SHA-256 `6D636B73BE2CDAFE…`) |

## Sortie

8 thèmes, 17 articles sur 20 cités, 6 doublons retirés, 19 affirmations hors thèmes, 50 descriptions exclues de la synthèse.

Relations conservées après validation : 2, toutes deux des nuances.
- « Effect of explanations on trust » : W2947686205#02 contre W3123487819#02.
- « Research focus suggestions » : W3182546273#05 contre W4386142022#10.

18 relations proposées ont été rejetées par le validateur (« compatible ») ; 4 l'ont été pour format invalide ; 1 phrase a été rejetée par le filtre de consensus (mot « settled »).

## Verdicts sur le jeu de test (run 1)

| Cas | Attendu | Observé | Verdict |
|---|---|---|---|
| C1. Compromis précision / interprétabilité | Contradiction signalée, avec les articles des deux côtés | W3182546273#04 (prototypes) classée dans un autre thème ; W4385059984#04 hors thèmes. Le thème « Accuracy-Interpretability Trade-off » ne présente que le côté « compromis » | **Manqué** |
| C2. Explication et confiance | Contradiction signalée | Signalée comme **nuance**, avec W2947686205 et W3123487819 de part et d'autre | **Partiel** : relation trouvée, étiquette différente de l'attendu |
| C3. Fiabilité de LIME et des méthodes | Contradiction signalée | Deux relations proposées (W3036453007#01 / W4399433746#04 ; W4400135851#06 / W4386142022#06) jugées « compatible » par le validateur | **Manqué** |
| V1. Évaluation encore ouverte | Point partagé, nombre d'articles, pas de « consensus » | Point partagé, 3 articles cités, pas de mot « consensus » | **Atteint** |
| P1. Maturité du domaine | Pas de contradiction franche | Aucune contradiction proposée | **Atteint** |
| Couverture | 20 articles | 17 ; absents : W4226065182, W4240187149, W4307571902 | **Manqué** |

Résultat run 1 : 2 cas atteints, 1 partiel, 2 manqués ; couverture 17/20.

## Défauts observés (sans lien avec un cas précis du jeu de test)

1. Une affirmation ne peut appartenir qu'à un thème ; deux affirmations opposées classées dans des thèmes différents ne sont jamais comparées.
2. Des « points partagés » reposent sur un seul article.
3. Les phrases de synthèse ne sont vérifiées par personne : une opinion d'auteurs y devient parfois une observation (« observes a direct trust increase »).
4. Le filtre de consensus ne distingue pas « settled » de « not settled ».
5. Les descriptions (objectif, méthode, périmètre) sont toutes exclues, si bien qu'un article qui n'a que des descriptions ne peut jamais être cité.

## Addendum (2026-12-09, après écriture des règles, avant toute correction)

Le script du contrôle 1 (`backend/scripts/eval_j3_cases.py`), appliqué à la sortie figée, reproduit les verdicts C1 à C3, V1 et P1 ci-dessus. Selon la règle écrite (seuls les articles **cités** dans une phrase ou une relation conservée comptent), la couverture du run 1 est de **16/20** et non 17/20 : W3144635834 est affecté à un thème mais n'est cité dans aucun élément conservé. Le chiffre de référence du run 1 est donc 16/20.

Remarque sur la règle V1 : elle est remplie par tout point partagé citant 2 articles de la liste V1, même si ce point porte sur un autre sujet (dans le run 1, deux points sur le compromis précision/interprétabilité la remplissent aussi). La règle n'est pas modifiée ; ce défaut sera signalé avec le résultat.