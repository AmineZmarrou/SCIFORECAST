# Rapport du jalon J2 : documents, index et fiches

Dates : 7 au 9 décembre 2026. Statut : **J2 validé. Critère T02 atteint avec la version fiche-v4 (38/40, soit 95 %).** **Version de référence : fiche-v5** (v4 complétée, audit de contrôle 20/20, 149 affirmations). Voir section 8.

## 1. Résumé

| Élément | Résultat |
|---|---|
| Articles du corpus pilote | 100 (session `20261207T192859Z-f44a6e`, sujet XAI, 2017–2025) |
| Texte intégral récupéré légalement | 60 articles |
| Fragments indexés | 4 908 |
| Fiches produites | 20, toutes en texte intégral |
| Affirmations conservées (fiche-v4) | 73, chacune avec 1 à 3 citations vérifiées |
| Audit humain T02 | 38 OUI, 2 PARTIEL, 0 NON sur 40, soit **95 %** (seuil 90 %) |
| Références inventées | aucune |
| Coût | 0 $ |
| Tests automatisés | 130 réussis |

## 2. Chaîne mise en place

| Étape | Outil (gratuit, open source) | Rôle |
|---|---|---|
| Récupération du texte intégral | httpx | Ne télécharge que les copies PDF ouvertes signalées par OpenAlex (éditeur, dépôts). Taille limitée, signature PDF vérifiée. |
| Extraction | PyMuPDF (AGPL) | Texte page par page, sections repérées, bibliographie retirée, caractères de contrôle supprimés |
| Découpage | code du projet | Fragments de 1 200 caractères, recouvrement de 200, coupe en fin de phrase, pages réelles de chaque fragment |
| Index hybride | Qdrant local, `BAAI/bge-small-en-v1.5` (MIT), BM25, fusion RRF | Recherche par sens et par mots-clés |
| Rédaction des fiches | Groq, `openai/gpt-oss-120b` (Apache 2.0), offre gratuite | Remplit la fiche avec 1 à 3 citations par affirmation |
| Vérification des citations | code du projet | Chaque citation doit exister dans le fragment cité, sans « ... » |
| Contrôles de reformulation | code du projet | Rejette une nuance supprimée ou un lien de cause ajouté |
| Relecture indépendante | Groq, `qwen/qwen3.8-27b` (autre famille de modèles) | Juge chaque affirmation contre ses citations et le texte qui les précède |

### Contenu réellement analysé (100 articles)

| Niveau | Articles | Remarque |
|---|---|---|
| Texte intégral | 60 | PDF ouvert téléchargé et lisible |
| Résumé seul | 27 | 15 articles fermés, et 12 dont le PDF ouvert n'a pas pu être récupéré (page HTML, accès 403) |
| Aucun contenu | 13 | Exclus de l'analyse de contenu, métadonnées conservées |

## 3. Fiches retenues : fiche-v4

Dossier : `data/fiches/20261207T192859Z-f44a6e/fiche-v4/` (JSON et Markdown).

| | Affirmations |
|---|---|
| Proposées par le rédacteur | 197 |
| Rejetées par la relecture indépendante (dont attribution) | 76 |
| Rejetées : citation avec « ... » | 22 |
| Rejetées : nuance supprimée | 14 |
| Rejetées : citation introuvable | 9 |
| Rejetées : lien de cause ajouté | 2 |
| Rejetées : format invalide | 1 |
| **Conservées** | **73** |

- **Citations :** 66 exactes, 7 identiques après retrait de la ponctuation, des ligatures ou des appels de note du PDF.
- **Types après corrections de l'audit :** 29 résultats, 24 descriptions, 18 opinions, 2 prédictions.
- **Fiches contenant chaque champ :** résultats 12, limites 11, perspectives 10, objectif 8, méthode 6, données ou contexte 4.
- **Traçabilité (NF07) :** chaque fiche enregistre le modèle rédacteur, le modèle relecteur, la version du prompt (`fiche-v4`, `critic-v3`), les tokens consommés et la date. Les affirmations rejetées restent listées dans la fiche, avec la raison du rejet.
- **Consommation :** 93 710 tokens pour la rédaction, 71 572 pour la relecture.

## 4. Critère T02

T02 exige 20 fiches auditées, au moins 90 % des affirmations échantillonnées soutenues par la source et aucune référence inventée.

| Exigence | Résultat |
|---|---|
| 20 fiches | 20 fiches, toutes relues par le second modèle |
| ≥ 90 % d'affirmations soutenues | **95 %** : 38 OUI, 2 PARTIEL, 0 NON sur 40 tirées au hasard parmi 73 (graine 23) |
| Aucune référence inventée | Vérifié par le code : identifiants d'articles et de fragments contrôlés ; titre, auteurs et DOI issus d'OpenAlex, jamais du LLM |

Suites de l'audit v4 :
- Les 2 affirmations PARTIEL (n° 18 et 28) ont été reformulées selon l'audit, et leurs citations revérifiées. Le score de 95 % est celui mesuré **avant** correction.
- Le **type** est vérifié séparément de T02 : 26 sur 40 étaient justes, soit 65 %. Les 14 types erronés ont été corrigés dans les fiches.
- Les 15 affirmations modifiées portent la mention « corrigé par l'audit humain ».
- Les verdicts sont enregistrés dans `data/audit/J2_verdicts_fiche-v4.json`.

## 5. Historique des versions

Chaque audit a porté sur 40 affirmations tirées au hasard. À partir de la v3, chaque version est auditée avec une graine nouvelle. Un échantillon qui a servi à corriger le système ne mesure plus sa qualité.

| Version | Affirmations conservées | Audit humain | Défaut principal relevé | Correction apportée par la version suivante |
|---|---|---|---|---|
| fiche-v1 | 198 | 45 % (18 OUI, 20 PARTIEL, 2 NON) | Détails ajoutés hors citation, nuances perdues, citations recousues avec « ... », types forcés | Règles de rédaction, citations contiguës obligatoires, type « description », relecture par un second modèle |
| fiche-v2 | 122 | 75 % (30 OUI, 10 NON) | Glissements fins acceptés par le relecteur : nuance supprimée, mot ajouté, portée déplacée, lien de cause | Rejet par le code des nuances supprimées et des liens de cause ajoutés ; mots absents des citations signalés au relecteur |
| fiche-v3 | 89 | 82,5 % (33 OUI, 7 PARTIEL) | Attribution : le travail d'un article cité présenté comme celui de l'article résumé | Le relecteur reçoit le texte qui précède la citation ; règle d'attribution explicite |
| **fiche-v4** | **73** | **95 % (38 OUI, 2 PARTIEL)** | Généralisation ponctuelle (2 cas) | — |

Toutes les versions sont conservées dans `data/fiches/<session>/`. Le dossier `fiche-v4-essai1/` garde un essai abandonné. Le texte précédant la citation y était aussi montré au rédacteur, qui l'a recopié comme citation dans 16 cas.

### Autres corrections faites pendant J2

- **Liens PDF :** toutes les copies ouvertes connues d'OpenAlex sont essayées. Le taux de récupération est passé de 1 article sur 5 à 3 sur 5 au premier essai.
- **Vérification des citations :** les ligatures (« ﬁ »), les tirets spéciaux et les appels de note collés aux mots sont tolérés. Un mot retiré, un chiffre changé ou un ordre inversé font toujours échouer la vérification.
- **Numéros de page :** chaque fragment porte les pages qu'il couvre réellement.
- **Caractères de contrôle :** 97 fragments de 23 articles contenaient des caractères invisibles qui cassaient le JSON. Ils ont été nettoyés et le texte réindexé.
- **Ingestion et génération reprenables :** un arrêt ne fait pas perdre le travail déjà fait.
- **Quotas Groq :** le client lit les quotas restants, attend avant d'être refusé et patiente après une coupure réseau.

## 6. Limites connues

- **Complétude faible :** 73 affirmations pour 20 fiches. 1 fiche est vide et 6 en ont 2 ou moins. Le gain de fidélité s'est fait au prix du contenu.
- **Typage :** 65 % de types justes sur l'échantillon. Les descriptions de méthodes ou de revues placées dans les résultats ou les limites devraient pouvoir recevoir le type « description ».
- **Fidélité reposant sur le relecteur :** le rédacteur suit mal la règle d'attribution (une seule affirmation nomme un travail cité). La fidélité vient surtout du relecteur, qui rejette près de 40 % des propositions, dont certaines fidèles.
- **Récupération des PDF :** 12 articles signalés ouverts n'ont pas pu être téléchargés. Ils sont analysés sur le résumé et signalés comme tels.
- **Sections :** leur repérage est heuristique. Dans certaines revues, une longue partie reste classée « introduction ».
- **Dépendance à un service gratuit distant :** Groq a refusé l'accès (HTTP 403) pendant environ une heure le 7 décembre. Son quota gratuit (environ 200 000 tokens par jour et par modèle) limite le nombre de versions complètes qu'on peut générer chaque jour. Le fournisseur peut aussi mettre à jour un modèle sans prévenir.
- **Licence :** PyMuPDF est sous AGPL. C'est sans conséquence pour un usage personnel ou académique, mais une diffusion commerciale fermée imposerait des obligations.

## 7. Fichiers et commandes

| Élément | Emplacement | Dans Git |
|---|---|---|
| Code | `backend/sciforecast/` (documents, index, llm, analysis) | oui |
| Tests | `backend/tests/` (130 tests) | oui |
| Fragments et état de l'ingestion | `data/documents/<session>/` | non |
| PDF téléchargés | `data/documents/pdf/` | non (NF02 : pas de redistribution) |
| Index Qdrant, modèles d'embeddings | `data/qdrant/`, `data/models/` | non |
| Fiches, grilles et verdicts d'audit | `data/fiches/`, `data/audit/` | non (contiennent des extraits d'articles) |

```powershell
cd backend
python -m sciforecast.cli ingest                 # PDF ouverts -> fragments -> index (reprenable)
python -m sciforecast.cli search "SHAP instability"
python -m sciforecast.cli fiches --limit 20      # rédaction + relecture (GROQ_API_KEY dans .env)
python -m sciforecast.cli fiches --reverify      # revérifier les citations sans rappeler le LLM
python scripts/audit_sample.py 40 <graine> fiche-v4
python -m sciforecast.cli repair                 # passe de complétude fiche-v4 -> fiche-v5
python scripts/audit_sample.py 20 31 fiche-v5 repaired   # audit de contrôle des affirmations réparées
python scripts/eval_critic.py fiche-v3 "6,11,17,31,34,37,38"   # filtres comparés à un audit passé
```

## 8. Passe de complétude : fiche-v5 (version de référence)

**But :** récupérer le contenu perdu sans baisser la fidélité validée en v4. Les fiches v4 ne sont pas modifiées ; le résultat est dans iche-v5/.

**Méthode (
epair-v1, commande python -m sciforecast.cli repair) :**
- Seules les affirmations rejetées dont les citations sont valides sont reprises (rejet par la relecture, nuance supprimée, lien de cause ajouté). Les citations ne changent pas ; seule la phrase est réécrite.
- Le rédacteur voit le motif du rejet et le texte qui précède la citation, et doit rester presque mot pour mot.
- La nouvelle phrase repasse tous les contrôles : citations, nuance, lien de cause, puis relecture indépendante. Seules les phrases jugées « supported » entrent dans la fiche, avec le texte d'origine dans 
epaired_from.
- Le type « description » est désormais admis dans les résultats et les limites (relecteur critic-v4).

| | fiche-v4 | fiche-v5 |
|---|---|---|
| Affirmations | 73 | **148** (dont 75 réparées) |
| Fiches avec 2 affirmations ou moins | 6 | 1 |
| Fiches avec objectif | 8 | 13 |
| Fiches avec méthode | 6 | 11 |
| Fiches avec données ou contexte | 4 | 9 |
| Fiches avec résultats / limites / perspectives | 12 / 11 / 10 | 16 / 16 / 15 |

Types en v5 : 56 résultats, 53 descriptions, 37 opinions, 2 prédictions. Coût de la passe : 0 $ (88 072 tokens).

**Audit de contrôle :** 20 affirmations tirées parmi les 75 réparées seulement (graine 31), dans `data/audit/J2_audit_fiche-v5_repaired.md`. La v5 ne remplaçait la v4 que si au moins 18 sur 20 étaient jugées fidèles.

**Résultat : 20/20 OUI (100 %). La fiche-v5 devient la version de référence** (`REFERENCE_FICHES_VERSION` dans `backend/sciforecast/config.py`).

Ce score porte uniquement sur les affirmations réparées ; les 73 autres viennent de la v4, déjà validée à 95 %. Sur 20 affirmations, l'incertitude reste large : un score de 20/20 reste compatible avec un taux réel d'environ 85 % ou plus.

Corrections de l'audit appliquées et tracées (`data/audit/J2_corrections_fiche-v5.json`, script `scripts/apply_audit_corrections.py`, citations revérifiées) :
- types corrigés : n° 1 et 14 en opinion, n° 3, 15 et 20 en result ;
- n° 2 reformulée pour être compréhensible seule (« The review identifies the replicability of post-hoc explainability methodologies as a persisting constraint ») ;
- n° 20 : « he » remplacé par l'auteur cité, Longo (2016), identifié dans le fragment précédent ;
- n° 7 scindée en deux affirmations, une limite (result) et une perspective (opinion), chacune avec sa propre citation.

Après corrections : **149 affirmations**. Les corrections de l'audit v4 sont aussi consignées dans `data/audit/J2_corrections_fiche-v4.json`.

| Audit | Échantillon | Fidélité | Types justes |
|---|---|---|---|
| fiche-v4 (T02) | 40 sur 73 | 95 % | 65 % |
| fiche-v5, contrôle | 20 sur 75 réparées | 100 % | 75 % |

## 9. Suite

**J3 (synthèse) :** regrouper les affirmations par thème, repérer convergences et contradictions (F10–F12), et valider le critère T03. J3 utilisera la fiche-v5 (149 affirmations).
