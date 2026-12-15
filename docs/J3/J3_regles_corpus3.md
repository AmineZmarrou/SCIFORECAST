# J3 : dernier essai, troisième corpus (GNN et découverte de médicaments), règles écrites avant le code

Écrites le 2026-12-14, **avant** toute modification du code de synthèse et avant la collecte du corpus. Décidé avec le relecteur après le résultat du second corpus (15/20). Les verdicts des corpus 1 et 2 restent « T03 non atteint ».

**C'est le dernier essai de J3.** Quel que soit le résultat, il n'y aura pas d'autre version ni d'autre corpus.

## Corrections (synthesis-v5), et seulement elles

Tirées des 5 éléments partiels du contrôle 2 du corpus 2 (`docs/J3/J3_corpus2_controle2.md`) et des rejets de forme du contrôle 3 :

1. **Contrôle du code des nuances** (déterministe) : une phrase est rejetée si
   - une affirmation citée contient une atténuation (« may », « can », « could », « might », « potential(ly) », « possible », « close to », « comparable », « approximately », « up to », « suggest ») et que la phrase n'en contient aucune ;
   - la phrase ajoute un quantificateur de fréquence ou de généralité (« often », « usually », « generally », « always », « typically », « commonly », « widely ») absent des affirmations citées ;
   - une affirmation citée fixe la valeur d'un paramètre (« epoch = 2 », « k = 5 », « ε = 1 ») et que la phrase ne reprend pas cette valeur ;
   - la phrase contient un nombre absent de toutes les affirmations citées.
2. **Relations mal formées redemandées une fois** : une relation rejetée parce qu'un côté ne contient pas d'identifiant valide du thème, ou parce qu'elle oppose un article à lui-même, est renvoyée une seule fois au rédacteur avec la liste des identifiants permis. Elle repasse ensuite par les mêmes contrôles et la même validation.
3. Consigne ajoutée au rédacteur et au relecteur : garder les valeurs de paramètres, les jeux de données et les conditions expérimentales des affirmations.

Aucun autre changement (seuils, modèles, autres prompts).

## Mesure de développement (non probante)

Les contrôles du point 1 peuvent être essayés sur les 20 éléments du contrôle 2 du corpus 2, qui les ont inspirés. Le résultat vérifie le code et n'entre dans aucun verdict.

**Résultat de la mesure de développement** (`scripts/dev_nuance_corpus2.py`, écrit après le code et avant le run) : sur les 20 éléments du contrôle 2 du corpus 2, les contrôles du code auraient rejeté **3 des 5 PARTIEL** (deux « epoch = 2 » omis, une atténuation perdue) et gardé **14 des 15 OUI** (une lacune rejetée à tort : elle reformule une affirmation atténuée sans reprendre l'atténuation). Les 2 PARTIEL non détectés (« close to » devenu « match » dans une phrase qui garde un autre « may » ; condition de partitionnement omise) relèvent du relecteur. Mesure optimiste : faite sur les éléments qui ont inspiré les règles.

## Corpus 3

- Requête `"graph neural network" AND "drug discovery"`, 2018-2025, 60 articles collectés, 45 ingérés, 30 fiches (fiche-v4, non auditées).
- Échantillon du contrôle 3 : graine 97, 24 affirmations, tiré **avant** la synthèse ; empreinte enregistrée dans Git.
- Synthèse : **un seul lancement** (relance seulement pour une panne technique, signalée).
- Grille du contrôle 2 : graine 101, 20 éléments, verdicts automatiques masqués.

## Préparation faite (2026-12-14, avant la synthèse évaluée)

- Session `20261214T104545Z-706fe8` : 60 articles collectés, 45 ingérés (18 en texte intégral). Une première tentative d'ingestion via l'API s'est arrêtée à cause du délai d'attente de l'orchestrateur (10 min) alors que le service `rag` l'a terminée ; délai porté à 3 h (commit `181298a`). Panne technique, sans effet sur les données.
- Fiches : 30, relecture done=29,failed=1 ; 122 affirmations conservées sur 240.
- Échantillon du contrôle 3 : `data/audit/J3_aveugle_sources_corpus3.md`, graine 97, 24 affirmations de 22 articles, empreinte SHA-256 commençant par `0376155E2AE14BAD`.

**Panne technique du premier lancement de la synthèse (2026-12-14).** Le lancement s'est arrêté pendant l'affectation des affirmations aux thèmes : un élément de la réponse du LLM était une chaîne de caractères au lieu d'un objet, et le code a planté au lieu de l'ignorer. Aucune synthèse n'a été produite. Correction (avant la relance) : un élément mal formé est ignoré dans les trois boucles concernées, comme dans le reste du code ; aucun changement pour les réponses correctes. La synthèse est relancée une fois, comme le permettent les règles.

**Deuxième panne technique (2026-12-14).** La relance est restée bloquée 1 h 45 sans produire de synthèse ni de message dans le journal du service. Cause non établie ; cause probable : le quota journalier gratuit de Groq, presque épuisé (60 requêtes restantes par modèle au moment de l'arrêt) après 60 fiches générées dans la journée, qui impose de longues attentes. Le lancement a été arrêté (redémarrage du service `synthesis`) avant d'avoir écrit quoi que ce soit. La synthèse sera relancée une fois, le quota renouvelé. Code inchangé.

**Troisième panne technique (2026-12-14, lancement de 14 h 23 UTC).** Cause établie cette fois : le journal du service montre des refus HTTP 429 de Groq et des attentes d'environ 11 à 12 minutes ; il restait 60 requêtes sur 100 par jour pour chaque modèle, insuffisant pour une synthèse complète. Lancement arrêté à 15 h 00 sans sortie. **Règle ajoutée avant la prochaine relance** : ne lancer la synthèse que si le quota journalier des deux modèles est renouvelé (au moins 95 requêtes restantes sur 100). Code inchangé.

## Contrôles et validation

- Contrôle 1 : non applicable (pas de contradictions connues écrites à l'avance).
- Contrôles 2 et 3 : faits par le relecteur lui-même, **sans IA**, le contrôle 3 avant d'ouvrir la synthèse.
- T03 atteint si : au moins 20 articles cités ; chaque thème cite ses sources ; contrôle 2 à au moins 18/20 OUI.
