# J3 : évaluation sur un second corpus (federated learning), règles écrites avant le run

Écrites le 2026-12-14, **avant** de compléter les fiches, de tirer l'échantillon et de lancer la synthèse évaluée. Toute modification ultérieure sera datée dans l'historique Git et signalée.

## Pourquoi un second corpus

Le corpus pilote (XAI) a servi à quatre séries de corrections (runs 1 à 4, `docs/J3_rapport.md`). Le mesurer une cinquième fois reviendrait à évaluer le système sur l'échantillon qui a servi à le corriger. Le run 4 reste le dernier run du pilote : son verdict « T03 non atteint » est inchangé.

## Corpus et code

- Session `20261212T115445Z-9a5dd8` : requête `"federated learning" AND privacy`, 2017-2025, 50 articles collectés, 40 ingérés.
- **Code de synthèse figé** : synthesis-v4, tel qu'au commit `1d13b3b` (run 4). Aucune modification des prompts, des seuils ni des relecteurs pour cette évaluation.
- Fiches : fiche-v4 (prompt du pilote), **non auditées sur ce corpus**. Le contrôle 2 juge la synthèse contre les affirmations des fiches ; il ne juge pas les fiches elles-mêmes.

## Préparation (avant la synthèse évaluée)

1. Relecture indépendante relancée pour les fiches dont elle a échoué (2 fiches). Aucune fiche existante n'est régénérée.
2. Fiches ajoutées jusqu'à 30 articles (ordre habituel : texte intégral d'abord, puis rang de pertinence).
3. **Échantillon du contrôle 3 tiré avant la synthèse** : graine 83, 24 affirmations de contenu, au plus 2 par article.
4. La synthèse existante (12/12/2026) est conservée dans `run0-non-evaluee/` et n'entre dans aucun verdict : elle a pu être vue dans l'interface.

## Préparation faite (2026-12-14, avant la synthèse évaluée)

- Fiches : 30 (relecture terminée pour 29 ; elle a de nouveau échoué pour 1, relancée une fois comme prévu). 98 affirmations conservées sur 251 proposées.
- Échantillon du contrôle 3 : `data/audit/J3_aveugle_sources_corpus2.md`, graine 83, 24 affirmations de 24 articles, empreinte SHA-256 commençant par `CC11B1944AA835F1`.

## Run évalué

- **Un seul lancement** de la synthèse. Une relance n'est permise que pour une panne technique (quota, réseau, VPN), signalée.
- Le contrôle 2 porte sur ce run : grille tirée avec la graine 89, 20 éléments, verdicts des relecteurs automatiques masqués.

## Contrôles

- **Contrôle 1 (cas attendus) : non applicable.** Il n'existe pas de jeu de contradictions connues écrit à l'avance pour ce corpus. C'est une limite déclarée : T03 demande que les contradictions connues soient signalées, ce qui ne peut pas être vérifié ici.
- **Contrôle 2 (fidélité)** : OUI / PARTIEL / NON, mêmes définitions que pour le pilote. Seuil : au moins 18 OUI sur 20.
- **Contrôle 3 (omissions, en aveugle)** : relations relevées par le relecteur sur l'échantillon, comparées à la synthèse.
- **Contrôles 2 et 3 faits par une personne, sans IA.** Un contrôle fait avec une IA est rapporté comme indicatif et ne peut pas valider T03.
- Le contrôle 3 est fait avant d'ouvrir la synthèse (onglet Synthèse, rapport PDF, `synthesis.md`). Si le relecteur a vu la synthèse non évaluée du 12/12, il le déclare et le contrôle est rapporté comme « non aveugle ».

## Validation de T03 sur ce corpus

Conditions : au moins 20 articles cités ; chaque thème cite ses sources (code) ; contrôle 2 à au moins 18/20 OUI, fait sans IA. Les résultats du contrôle 3 et l'absence de contrôle 1 sont rapportés avec le verdict.
