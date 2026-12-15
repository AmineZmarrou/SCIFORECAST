# J3 : contrôle 2 (fidélité), run 3

Grille `data/audit/J3_fidelite_run3.md` (graine 59, 20 éléments, verdicts de Qwen masqués). Verdicts reçus le 2026-12-12. **Relecture assistée par IA**, déclarée comme telle par le relecteur.

| N° | Type | Verdict | Étiquette (relations) | Remarque du relecteur |
|---|---|---|---|---|
| 1 | relation | PARTIEL | nuance | Performance « comparable ou supérieure » transformée en haute performance absolue. |
| 2 | relation | OUI | nuance | Distinction pertinente entre tests de cohérence et capacité à expliquer un modèle. |
| 3 | lacune | PARTIEL | | L'absence de mécanismes détaillés doit être limitée aux extraits fournis. |
| 4 | point partagé | PARTIEL | | Un seul article affirme explicitement la prédominance de l'évaluation qualitative. |
| 5 | lacune | OUI | | Lacune correctement limitée aux affirmations citées. |
| 6 | synthèse | OUI | | Fidèle à la revue. |
| 7 | lacune | PARTIEL | | Conséquence sur l'évaluation standardisée ajoutée sans preuve explicite. |
| 8 | synthèse | OUI | | Fidèle dans le contexte de la XAI. |
| 9 | relation | PARTIEL | compatible | Compromis utilisabilité / coût informatique extrapolé. |
| 10 | synthèse | OUI | | Fidèle à la citation. |
| 11 | synthèse | OUI | | Formulation interrogative conservée. |
| 12 | synthèse | PARTIEL | | La confiance est un effet secondaire ; distinction insuffisamment conservée. |
| 13 | synthèse | OUI | | Attribution et contenu corrects. |
| 14 | synthèse | OUI | | Fidèle aux limites de SHAP et LIME. |
| 15 | point partagé | OUI | | Deux articles distincts soutiennent la même proposition. |
| 16 | synthèse | OUI | | Fidèle à la source. |
| 17 | synthèse | OUI | | Reformulation fidèle de l'opinion des auteurs. |
| 18 | point partagé | PARTIEL | | Deux propositions complémentaires présentées comme un point partagé. |
| 19 | relation | PARTIEL | nuance | « directly boosts trust » change la nature secondaire de l'effet. |
| 20 | lacune | OUI | | Lacune délimitée aux affirmations disponibles. |

## Résultat

- **OUI 12/20 (60 %), PARTIEL 8, NON 0.** Seuil : 18/20. **Non atteint.**
- Par type : synthèse 8/9, lacunes 2/4, points partagés 1/3, relations 1/4.
- Étiquettes des relations : le système les avait toutes étiquetées « nuance ». Le relecteur en garde 3 comme nuances et juge la quatrième (n° 9) « compatible ».
- Les 20 éléments avaient tous été jugés « supported » par Qwen, sinon ils n'auraient pas été conservés. Qwen et le relecteur ne sont donc d'accord que sur 12 éléments : le relecteur automatique est trop indulgent sur l'attribution, la force et la portée.
