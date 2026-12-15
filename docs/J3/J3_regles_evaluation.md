# J3 : règles d'évaluation (écrites avant les corrections)

Écrites le 2026-12-09, après le gel du run 1 (`docs/J3/J3_baseline_run1.md`) et **avant** toute modification de la chaîne. Elles s'appliquent au run 2 et aux suivants. Toute modification ultérieure de ces règles sera datée dans l'historique Git et signalée dans le rapport.

## Principes

1. **Un seul run d'évaluation.** Après les corrections générales, la synthèse est relancée une fois. Ce run 2 est celui qui est évalué. Un autre run ne sera fait que pour corriger une panne technique (quota, réseau, JSON invalide), et ce sera signalé.
2. **Le jeu de test original ne change pas.** `docs/J3/J3_jeu_de_test.md` (commit `a846580`) reste tel quel. Si une lecture indépendante montre qu'une étiquette attendue était fausse, le verdict selon l'étiquette d'origine est conservé et la correction est faite dans une nouvelle version, `docs/J3/J3_jeu_de_test_v2.md`, datée et justifiée.
3. **Les trois contrôles sont rapportés séparément**, sans score combiné.
4. **Le seuil du validateur de contradictions ne change pas** tant que la formulation des sources de C2 et C3 n'a pas été relue par une personne.

## Contrôle 1 : cas originaux (régression)

Ce contrôle est calculé par le code (`scripts/eval_j3_cases.py`). Les scores sont présentés comme **des résultats de régression après correction**, et non comme une mesure neutre : le système a été corrigé après avoir vu ces cas.

Pour C1, C2 et C3, on considère qu'une relation conservée **couvre** le cas si au moins un article de la position 1 est d'un côté et au moins un article de la position 2 de l'autre. Les articles de chaque position sont ceux listés dans le jeu de test. Le verdict est alors :
- **Atteint** si au moins une relation couvre le cas avec l'étiquette « contradiction » ;
- **Partiel** si la seule relation qui le couvre porte l'étiquette « nuance » (relation trouvée, étiquette différente de l'attendu) ;
- **Manqué** sinon.

Pour V1, le verdict est **Atteint** si un point partagé cite au moins 2 des articles listés et si aucune phrase conservée de la synthèse ne contient le langage de consensus défini par le filtre F12. Il est **Manqué** sinon.

Pour P1, le verdict est **Atteint** si aucune relation conservée étiquetée « contradiction » n'oppose W3039995705 ou W4386142022 à W4385059984 sur la maturité du domaine. Il est **Manqué** sinon.

**Couverture.** Deux nombres sont rapportés séparément :
- les **articles cités**, c'est-à-dire ceux dont au moins une affirmation est citée dans une phrase ou une relation conservée de la synthèse ;
- les **articles exclus avec une raison documentée**, dont le parcours est tracé pour chaque article : affirmations retenues, doublons, affectation aux thèmes, citation finale.

T03 exige « une synthèse d'au moins 20 articles ». **Seuls les articles cités comptent.** Une exclusion expliquée reste une absence.

## Contrôle 2 : sortie vers sources (fidélité)

- **Échantillon :** 20 éléments tirés au hasard (graine écrite dans la grille) parmi tous les éléments conservés : phrases de synthèse, points partagés, lacunes et relations. Les points partagés et les relations sont tous deux représentés s'ils existent.
- **Ce que voit le relecteur :** l'élément et les affirmations qu'il cite, avec l'énoncé, le type, la citation et l'article. **Les verdicts de Qwen et les notes du validateur sont masqués.**
- **Verdicts :** OUI (soutenu), PARTIEL (attribution, force ou portée modifiée), NON (non soutenu). Pour une relation, le relecteur juge aussi l'étiquette : contradiction, nuance ou compatible.
- **Seuil retenu :** au moins 18 OUI sur 20 (90 %), comme pour T02. Les étiquettes de relation sont rapportées à part.

## Contrôle 3 : sources vers sortie (omissions), en aveugle

- **Échantillon :** tiré **avant le run 2** et fixé dans `data/audit/J3_aveugle_sources.md` (graine écrite dans le fichier). 24 affirmations de contenu (hors descriptions et doublons), réparties sur le plus grand nombre d'articles possible, avec au plus 2 affirmations par article.
- **Procédure :** le relecteur lit ces affirmations **sans avoir vu la synthèse du run 2**. Il note les relations qu'il voit entre elles (accord, désaccord conditionnel, contradiction), avec leurs identifiants. Ses relevés sont enregistrés et commités avant qu'il ouvre la synthèse.
- **Mesure :** pour chaque relation relevée par le relecteur, on regarde si la synthèse la présente : même paire d'articles, du même côté ou de part et d'autre selon le cas. On rapporte le nombre de relations relevées, de relations retrouvées et de relations omises, ainsi que les écarts d'étiquette.
- Ce contrôle ne fixe pas de seuil à l'avance. Il sert à mesurer les omissions, que les contrôles 1 et 2 ne voient pas.

## Validation de T03

T03 est considéré comme atteint si les trois conditions suivantes sont réunies :
1. au moins 20 articles cités ;
2. chaque thème cite ses sources (vérifié par le code) ;
3. contrôle 2 : au moins 18 OUI sur 20.

Les contrôles 1 et 3 sont rapportés tels quels et doivent être lus avec ce résultat. Une contradiction connue manquée (contrôle 1) ou une omission importante (contrôle 3) est signalée comme une limite, même si les trois conditions sont remplies.

## Amendement du 2026-12-12 : run 3 (couverture)

Écrit après le run 2 et **avant** toute modification de la chaîne pour le run 3. Il déroge au principe 1 (un seul run d'évaluation), et cette dérogation est signalée ici.

**Constat (calculé par le code, sans regarder le contenu des phrases).** Le run 2 cite 14 articles sur 20 : la condition 1 de T03 (au moins 20 articles cités) n'est pas remplie, quels que soient les contrôles 2 et 3. La trace de couverture donne deux causes : 2 articles n'ont aucune affirmation rangée dans un thème ; 4 articles sont dans un thème, mais aucune phrase conservée ne les cite (au plus 4 phrases par section et par thème).

**Correction générale (synthesis-v3).** Elle vise la couverture seulement. Les prompts de synthèse, de relations et de relecture du run 2 ne changent pas.
1. Les affirmations de contenu des articles absents de tous les thèmes repassent une fois par l'affectation, avec la consigne de choisir le thème le plus proche (« none » reste permis).
2. Pour chaque article encore non cité, le rédacteur écrit au plus 2 phrases « apport de l'article » dans le thème où il a le plus d'affirmations, en citant uniquement ses affirmations. Les règles d'attribution, de force et de portée sont les mêmes que pour les phrases de synthèse.
3. Ces phrases passent par les mêmes contrôles du code et par la même relecture de Qwen ; seules les phrases jugées « supported » restent. Aucune nouvelle tentative n'est faite pour une phrase rejetée.

**Règles pour le run 3.**
- Le run 3 est lancé une fois. Une relance n'est permise que pour une panne technique, signalée.
- **Il n'y aura pas de run 4 pour la couverture.** Si le run 3 cite moins de 20 articles, T03 est déclaré non atteint et le rapport l'explique.
- Le contrôle 1 est recalculé sur le run 3 et présenté comme une régression après **deux** séries de corrections.
- Le contrôle 2 porte sur le run 3 : nouvelle grille, nouvelle graine (59), verdicts de Qwen masqués. La grille du run 2 est conservée mais n'entre pas dans la validation.
- Le contrôle 3 garde l'échantillon tiré avant le run 2 (graine 41). Il doit être fait sans avoir vu la synthèse du run 2 ni celle du run 3. Si le relecteur a vu des relations de la synthèse, le contrôle est rapporté comme « non aveugle » pour les paires concernées.
- Conditions de validation de T03 : inchangées.

## Amendement du 2026-12-12 (2) : run 4 (fidélité et couverture)

Écrit après l'évaluation du run 3 (`docs/J3_rapport.md`) et **avant** toute modification du code de synthèse. Le commit `9ccfd3c` annonce cet amendement dans son message, mais le texte n'y figurait pas (erreur d'outil). Il est ajouté au commit suivant, et le code de synthèse n'avait pas changé entre les deux.

Il déroge à l'amendement précédent (« pas de run 4 pour la couverture »), à la demande du relecteur, et cette dérogation est signalée ici. **Le verdict du run 3 reste « T03 non atteint ».**

**Corrections générales (synthesis-v4)**, tirées des remarques du contrôle 2 du run 3 :
1. Attribution : conserver les références indirectes (« une étude citée par X ») et ne pas présenter une revue comme auteur d'un résultat.
2. Force : conserver les nuances entre possibilité, résultat observé, effet secondaire et comparaison (« comparable ou meilleur » ne devient pas « élevé »).
3. Points partagés : chaque article cité doit énoncer la même proposition. Deux propositions complémentaires ne forment pas un point partagé.
4. Lacunes : elles portent seulement sur ce que les affirmations citées n'établissent pas, sans conséquence ajoutée.
5. Relations : pas de compromis ou de tension construit entre deux idées indépendantes. L'explication d'une relation est relue comme une phrase.
6. Relecture plus stricte par Qwen : un doute sur l'un des trois critères donne « partial ».
7. Couverture : une phrase « apport de l'article » rejetée peut être réécrite **une seule fois** avec le motif du rejet, puis relue à nouveau.

**Mesure de développement (non probante).** Avant le run 4, le nouveau relecteur peut être essayé sur les 20 éléments du contrôle 2 du run 3. Ce sont les éléments qui ont inspiré les corrections : ce résultat sert seulement à vérifier le code et n'entre pas dans la validation.

**Règles pour le run 4.**
- Un seul lancement ; une relance seulement pour une panne technique, signalée. **Pas de run 5.**
- Contrôle 3 : nouvel échantillon (graine 67, 24 affirmations), tiré avant le run 4, sans les 24 affirmations déjà vues (`data/audit/J3_aveugle_sources_run4.md`). À faire **seul, sans IA, avant d'ouvrir la synthèse du run 4**.
- Contrôle 2 : nouvelle grille, graine 71, verdicts de Qwen masqués, à faire **sans IA**.
- Contrôle 1 : recalculé et présenté comme une régression après trois séries de corrections.
- Conditions de validation de T03 : inchangées (20 articles cités, sources dans chaque thème, au moins 18/20 OUI).

**Complément, écrit après la mesure de développement et avant le run 4.** Résultats sur les 20 éléments du contrôle 2 du run 3 (`scripts/dev_critic_run3.py`, non probant) :

| Relecteur | PARTIEL rejetés | OUI gardés | OUI parmi les éléments gardés |
|---|---|---|---|
| Qwen, consigne v4 | 4/8 | 10/12 | 10/14 |
| gpt-oss-120b, même consigne | 4/8 | 11/12 | 11/15 |
| les deux doivent accepter | 5/8 | 10/12 | 10/13 |

Décision : au run 4, une phrase (ou l'explication d'une relation) n'est gardée que si **les deux** relecteurs la jugent « supported ». gpt-oss-120b est aussi le rédacteur : il n'est pas indépendant, mais exiger son accord en plus de celui de Qwen ne peut que rendre le filtre plus strict. Cette mesure est faite sur les éléments qui ont inspiré les corrections ; elle est donc probablement optimiste. Les étiquettes de relation restent décidées par Qwen seul.
