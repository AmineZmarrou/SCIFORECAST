# J3 : second corpus (federated learning), run 1

Règles : `docs/J3/J3_regles_corpus2.md`. Synthèse lancée une fois le 2026-12-14 (synthesis-v4, code du run 4 du pilote, sans modification), sans panne technique. Sorties figées dans `data/synthesis/20261212T115445Z-9a5dd8/run1/`.

Ce document ne donne que des comptes, pour ne pas fausser le contrôle 3.

## Résultats calculés par le code

| | |
|---|---|
| Fiches | 30 ; 27 avec au moins une affirmation conservée |
| Thèmes | 5 |
| **Articles cités** | **20 sur 27** (condition 1 de T03 : au moins 20, **remplie**) |
| Phrases de synthèse | 17 |
| Points partagés | 2 |
| Lacunes | 5 |
| Apports d'articles | 4 |
| Relations (nuances, contradictions) | 2, aucune entre thèmes |
| Phrases sans source ; identifiants inconnus | 0 ; aucun (condition 2, **remplie**) |

Les 7 articles non cités n'ont aucune affirmation rangée dans un thème partagé par au moins deux articles.

## Contrôles humains (sans IA)

1. **Contrôle 3, en premier** : `data/audit/J3_aveugle_sources_corpus2.md` (graine 83, 24 affirmations de 24 articles, tirées avant la synthèse). Notez les relations entre affirmations **avant** d'ouvrir la synthèse de cette session (onglet Synthèse, rapport PDF, `synthesis.md`). Si vous avez vu la synthèse du 12/12, dites-le.
2. **Contrôle 2 ensuite** : `data/audit/J3_fidelite_corpus2.md` (graine 89, 20 éléments : 10 phrases de synthèse, 3 lacunes, 3 apports d'articles, 2 points partagés, 2 relations). OUI / PARTIEL / NON ; pour les relations, l'étiquette retenue.
3. **Contrôle 1** : non applicable (pas de jeu de contradictions connues pour ce corpus), limite déclarée.

T03 est atteint sur ce corpus si le contrôle 2 donne au moins 18 OUI sur 20, fait sans IA.
