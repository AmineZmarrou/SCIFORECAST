# J4 : relecture des preuves des scénarios (faite par l'assistant, pas par une personne)

Date : 2026-12-15. Chaque preuve tirée d'une fiche (`backend/sciforecast/trends/scenarios.py`) a été confrontée à l'affirmation qu'elle cite (fiche-v5, validée par audit humain en J2). Cette relecture **ne remplace pas** la relecture humaine demandée pour lever la réserve sur T04.

| Scénario | Preuve | Ce que dit l'affirmation | Jugement |
|---|---|---|---|
| haut | W3039995705#11 | prédiction (2020) : la pertinence de la XAI devrait augmenter | pertinente ; c'est une anticipation d'auteurs, présentée comme telle |
| haut | W4220941667#05 | prédiction (2022) : rôle croissant de la XAI en recherche scientifique | pertinente ; même réserve |
| haut | W4399433746#06 | opinion (2024) : l'imagerie médicale suit la littérature XAI en santé | indirecte : décrit une orientation de recherche, pas une croissance |
| haut | W3123487819#04 | résultat (2021) : quantifier l'explicabilité reste un défi ouvert | indirecte : un problème ouvert n'implique pas une hausse des publications |
| central | W4385059984#12 | opinion (2023) : l'article vise la normalisation de l'IA digne de confiance | **faible** : décrit le but d'un article, ne dit rien de la croissance |
| bas | W4385059984#12 | la même affirmation | **faible, et utilisée aussi pour le scénario central** : une même preuve ne peut pas départager deux scénarios opposés |
| bas | W4386142022#07 | opinion (2023) : l'IA responsable souffre d'un coût de délibération morale | **hors sujet** : parle du coût de calcul, pas d'un déplacement des publications vers l'étiquette « IA responsable » |

## Constat

- Le scénario **haut** a les preuves les plus solides (deux anticipations d'auteurs, plus les mesures de J4 et J5).
- Les scénarios **central** et **bas** reposent surtout sur les **mesures** (mots-clés, croissance annuelle, rupture de couverture) ; leurs preuves tirées des fiches sont faibles ou hors sujet.
- Aucune preuve ne contredit son scénario ; aucune probabilité n'est attribuée.

## Ce qui reste à décider par une personne

1. Garder, reformuler ou retirer les deux preuves faibles (W4385059984#12 en double, W4386142022#07).
2. Valider les hypothèses elles-mêmes (section 5 du rapport PDF du pilote).

Tant que ce n'est pas fait, T04 reste « atteint sur la forme, hypothèses non relues par une personne ».
