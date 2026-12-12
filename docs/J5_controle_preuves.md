# J5 : contrôle des preuves (F16)

Date : 2026-12-12. Commande : `python -m sciforecast.cli verify`. Résultats : `data/verification/20261207T192859Z-f44a6e/verification.json`. Services gratuits uniquement (Crossref, doi.org) ; environ 200 requêtes, mises en cache.

## 1. Existence des références (100 articles du corpus pilote)

| Statut | Articles | Règle |
|---|---|---|
| vérifiée | 88 | DOI connu de Crossref, titre semblable à au moins 60 %, année à ±1 an |
| existe (métadonnées non comparées) | 9 | DOI absent de Crossref mais enregistré auprès de doi.org (DataCite : arXiv, Zenodo…) |
| sans DOI | 2 | rien à vérifier hors d'OpenAlex |
| métadonnées différentes | 1 | voir ci-dessous |
| introuvable | 0 | |

Écart : **W4320015857** (DOI 10.1109/tii.2023.3240601). Le titre correspond. Crossref date le numéro imprimé de janvier 2025, alors qu'OpenAlex donne 2023 (mise en ligne anticipée, année inscrite dans le DOI). La référence existe : l'écart vient des deux dates de publication. La règle de ±1 an n'est pas modifiée après coup ; l'écart est simplement expliqué ici.

## 2. Rétractations

- Drapeau `is_retracted` d'OpenAlex : 0 article (filtre de collecte de J1).
- Avis liés aux DOI dans Crossref (rétractation, retrait, expression de préoccupation, Retraction Watch) : **0**.

## 3. Soutien textuel

- Les **149 affirmations** de fiche-v5 ont été revérifiées par le code : chaque citation est retrouvée dans les fragments cités du texte source. **149 soutenues, 0 à revoir.**
- Tous les identifiants cités par la synthèse actuelle (run 4) désignent une affirmation existante.
- Ce contrôle prouve que les citations existent dans le texte. Il ne prouve pas qu'une affirmation résume fidèlement sa citation : c'est ce que mesurent les audits humains de J2 (T02 : 95 %, puis 20/20 sur les affirmations ajoutées).

## 4. Non fait : recherche de contre-preuves

F16 mentionne aussi les contre-preuves. Ce n'est pas fait. Il faudrait chercher, pour chaque point de la synthèse, des passages qui le contredisent dans tout le corpus (index de recherche) puis les juger. Ce jugement demande un LLM et une relecture humaine, et il bute sur la même difficulté que les relations en J3 : le run 4 ne garde aucune divergence. Ce sera à reprendre avec un nouveau jeu de test.

## Statut

F16 : **partiel**. Les références, les rétractations et le soutien textuel sont faits ; la recherche de contre-preuves ne l'est pas.
