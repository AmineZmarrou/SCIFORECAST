# J5 : protocole des tests historiques (F17, T05)

Écrit le 2026-12-12, **avant** le calcul des résultats de J5. Les résultats de sélection de J4 (coupures 2022 à 2024, `docs/J4_rapport.md`) étaient déjà connus. C'est pourquoi le protocole évalue la **procédure** de J4 de bout en bout, et non le modèle qu'elle a choisi.

## Données

- Indicateur : la part `xai_in_ai / ai` de J4 (`data/trends/trends.json`). Aucun nouvel appel à OpenAlex.
- Années utilisables : à partir de la première année avec au moins 20 travaux (2018), comme en J4. L'année 2026, incomplète, est exclue.
- **Fuite temporelle (déclarée, non corrigée).** Les comptes sont ceux visibles aujourd'hui. OpenAlex a ajouté et reclassé des travaux depuis 2020 : la série « vue fin 2020 » n'est pas disponible. Les erreurs mesurées sont donc probablement plus faibles qu'en conditions réelles.

## Coupures

1. **Coupures fixées par F17** : 31/12/2020, 2021 et 2022, horizon 2 ans.
2. **Garde-fou F14** : pas de prévision avec moins de 5 années d'historique. À la coupure 2020, il y a 3 années (2018-2020) ; à 2021, il y en a 4. Ces deux coupures sont donc **déclarées non prévisibles**. Ce n'est pas un échec du modèle, c'est la règle.
3. **Essai sous le garde-fou (exploratoire, hors T05).** Pour les coupures 2020 et 2021, les modèles sont aussi essayés avec 3 années minimum. L'essai montre ce qu'aurait donné une extrapolation sur un historique court ; il n'entre dans aucun verdict.
4. **Coupures supplémentaires** : 2023 (horizon 2 : 2024, 2025) et 2024 (horizon 1 : 2025), pour atteindre les 3 fenêtres de T05 sous le garde-fou. Ce sont les fenêtres de J4 : elles ne sont pas nouvelles, et c'est déclaré.

## Ce qui est évalué

À chaque coupure *c*, la procédure de J4 est rejouée **avec les seules données ≤ c** :
- elle choisit le modèle à partir de ses propres tests internes (coupures internes < *c*, cibles ≤ *c*, garde-fou compris) ;
- elle garde la baseline si aucun modèle ne la bat, ou s'il n'existe aucun test interne ;
- elle prévoit *c*+1 et *c*+2, avec l'intervalle empirique de J4 si au moins 2 erreurs passées existent à cet horizon.

On compare, sur les mêmes cibles : la procédure, la baseline (`naive`) et chaque modèle fixe.

## Mesures rapportées

- Pour chaque prévision : coupure, horizon, valeur prévue, valeur observée, erreur relative. Les cibles en 2025 sont marquées (rupture de couverture de la source).
- Erreur relative moyenne de la procédure et de la baseline, et nombre de prévisions.
- Couverture des intervalles : nombre de valeurs observées comprises dans l'intervalle prévu.

## Critère T05

T05 est atteint si : au moins 3 fenêtres sont évaluées sous le garde-fou, la comparaison à la baseline est faite sur les mêmes cibles, et toutes les erreurs sont documentées. **T05 ne demande pas que la procédure batte la baseline** ; ce résultat est rapporté tel quel, même négatif.

Avec si peu de prévisions (7 au plus), aucune conclusion générale sur la qualité d'un modèle n'est permise. Ce sera écrit dans le rapport.
