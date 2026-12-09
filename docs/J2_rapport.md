# Rapport du jalon J2 : documents, index et fiches

Date : 2026-12-07. Statut : **fiche-v1 refusée à l'audit T02 (45 % de OUI) ; fiche-v2 refusée (75 %) ; fiche-v3 refusée (82,5 %) ; **fiche-v4 validée : T02 atteint (95 %)**.

## Chaîne mise en place

| Étape | Outil (gratuit, open source) | Résultat sur le corpus pilote |
|---|---|---|
| Récupération légale du texte intégral | httpx ; uniquement les copies PDF ouvertes signalées par OpenAlex (éditeur, dépôts) | 60 PDF récupérés sur 85 articles signalés ouverts |
| Extraction et sections | PyMuPDF (AGPL) ; bibliographie retirée | sections et pages conservées pour chaque fragment |
| Découpage | 1 200 caractères, recouvrement 200, coupe en fin de phrase | 4 909 fragments |
| Index hybride | Qdrant local + BAAI/bge-small-en-v1.5 (MIT) + BM25, fusion RRF | recherche par sens et par mots-clés |
| Fiches | Groq, `openai/gpt-oss-120b` (Apache 2.0), offre gratuite | 20 fiches |
| Vérification des citations | code déterministe | 198 / 216 affirmations retrouvées (92 %) |

### Contenu réellement analysé (100 articles)

| Niveau | Articles | Remarque |
|---|---|---|
| Texte intégral | 60 | PDF ouvert téléchargé et lisible |
| Résumé seul | 27 | 15 articles fermés + 12 dont le PDF ouvert n'a pas pu être récupéré (page HTML, 403…) |
| Aucun contenu | 13 | exclus de l'analyse de contenu, métadonnées conservées |

## Fiches (F08, F09)

- 20 fiches, toutes en texte intégral (priorité donnée au texte intégral, puis au rang de pertinence).
- Chaque affirmation porte un type (`result`, `opinion`, `prediction`), les identifiants des fragments et une citation.
- Champs absents marqués « non disponible » : données/contexte dans 10 fiches, méthode dans 6, objectif dans 4. Une grande partie du corpus est faite d'articles de synthèse, sans protocole expérimental.
- Répartition des types : 124 opinions, 43 résultats, 31 prédictions. Cohérent avec un corpus de revues de littérature.
- Coût : 0 $. 76 122 tokens au total, environ 3 800 par fiche. Fichiers : `data/fiches/<session>/` (JSON + Markdown).

## Vérification automatique des citations (NF04)

Une affirmation est conservée seulement si sa citation est retrouvée dans les fragments qu'elle cite :

| Type de correspondance | Affirmations | Signification |
|---|---|---|
| exacte | 145 | citation présente telle quelle (casse, espaces et typographie normalisés) |
| normalisée | 9 | identique une fois la ponctuation, les ligatures (ﬁ) et les appels de note du PDF retirés |
| par segments | 44 | citation avec « ... » dont chaque morceau (au moins 15 caractères) figure dans l'ordre |
| rejetée | 18 | citation introuvable, mal recopiée ou morceaux trop courts ; listée à part dans la fiche |

Une première version de la vérification, trop stricte, n'en retrouvait que 57 % : les écarts venaient des ligatures du PDF (« ﬁ »), des tirets insécables et des citations avec « ... ». Les fiches ont été revérifiées sans nouvel appel au LLM. Les cas qui doivent toujours échouer sont testés : mot retiré (« not »), chiffre modifié, mot remplacé, ordre inversé, segments trop courts.

## Critère T02 : pas encore validé

T02 demande : 20 fiches auditées, au moins 90 % des affirmations échantillonnées soutenues par la source, aucune référence inventée.

- **Aucune référence inventée : vérifié.** Les identifiants d'article et de fragment sont contrôlés par le code ; les métadonnées (titre, auteurs, DOI) viennent d'OpenAlex, pas du LLM.
- **90 % d'affirmations soutenues : à auditer.** Le contrôle automatique prouve que la citation existe. Il ne prouve pas que la phrase reformulée par le LLM dit la même chose que la citation, ni que le type est juste. La grille d'audit de 40 affirmations tirées au hasard est dans `data/audit/J2_audit.md` (hors Git car elle contient des extraits d'articles).

## Limites connues

- 12 articles signalés ouverts n'ont pas pu être téléchargés (pages HTML d'éditeur, accès 403). Ils sont analysés sur le résumé et signalés comme tels.
- Le repérage des sections est heuristique : dans certaines revues, une longue partie reste classée « introduction ».
- Le quota gratuit de Groq (8 000 tokens par minute) impose environ une fiche par minute ; les attentes sont gérées automatiquement.
- Le LLM est distant : le nom du modèle et la version du prompt sont enregistrés dans chaque fiche (NF07), mais le fournisseur peut mettre à jour le modèle.

## Audit T02 de fiche-v1 et version 2

**Résultat de l'audit v1** (40 affirmations, graine 7) : 18 OUI (45 %), 20 PARTIEL, 2 NON ; 20 types sur 40 corrects. Seuil : 90 %. **T02 non atteint.**

Causes relevées dans les remarques de l'audit, et corrections de fiche-v2 :

| Défaut observé en v1 | Correction en v2 |
|---|---|
| Détails ajoutés hors citation (Caltech-101, Freddie Mac, soins intensifs) | Règle de rédaction : chaque détail doit figurer dans une citation ; 1 à 3 citations par affirmation |
| Nuance perdue (« suggest » devient un fait, un objectif devient un résultat) | Règle explicite sur le degré de certitude, contrôlée par la relecture |
| Citations recousues avec « ... » | Refusées par le code (30 affirmations rejetées) |
| Types faux (objectif et méthode forcés en opinion, recommandations en prédiction) | Type « description » pour objectif, méthode et contexte ; types admis par champ |
| Aucun contrôle de la reformulation | Relecture indépendante par un second modèle (Qwen 3.8 27B, autre famille), par lots de 5 ; seules les affirmations jugées « supported » sont conservées |

Autre correction : 97 fragments de 23 articles contenaient des caractères de contrôle invisibles issus des PDF ; ils cassaient le JSON. Ils sont nettoyés et le texte réindexé.

**Résultats fiche-v2** (20 fiches, toutes relues) :

| | Affirmations |
|---|---|
| Proposées par le rédacteur | 232 |
| Rejetées : citation avec « ... » | 30 |
| Rejetées : citation introuvable ou fragment inconnu | 8 |
| Rejetées par la relecture (partial / unsupported) | 72 |
| **Conservées** | **122** |

Types conservés : 68 result, 31 opinion, 22 description, 1 prediction.

La relecture est faite par un modèle : elle peut se tromper dans les deux sens. Seul l'audit humain valide T02. Grille v2 : data/audit/J2_audit_fiche-v2.md (40 affirmations, graine 7). Les fiches v1 auditées sont conservées dans data/fiches/<session>/fiche-v1/.

Coût : 0 $. Incident : Groq a renvoyé HTTP 403 (« Access denied ») pendant environ une heure, puis l'accès est revenu sans changement de notre côté.

## Audit T02 de fiche-v2 et version 3

**Résultat de l'audit v2** (40 affirmations, graine 7) : 30 OUI (75 %), 10 NON. **T02 non atteint.** Les 10 NON avaient tous été jugés « supported » par le relecteur : il laissait passer les glissements fins.

| Glissement relevé | Audit v2 | Correction v3 |
|---|---|---|
| Nuance supprimée (« usually », « mostly », « least likely ») | 17, 29, 32 | rejet par le code si la citation contient une nuance que l'affirmation n'a plus |
| Information ajoutée (pluriel, « detection », « vehicles ») | 10, 26, 33 | mots absents des citations signalés au relecteur ; règle de rédaction |
| Portée ou sujet déplacé (une section devient l'article, travail des auteurs présenté comme futur) | 4, 12, 16 | règles de rédaction et de relecture explicites |
| Lien de cause ajouté entre deux citations | 35 | rejet par le code |

**Évaluation des nouveaux filtres sur l'échantillon v2** (scripts/eval_critic.py) : 9 NON sur 10 attrapés ; 10 OUI sur 30 rejetés à tort ; 20 des 21 affirmations conservées étaient OUI (95 %). Le seul NON non attrapé est le n° 12 (section 8 présentée comme objectif de la revue).

**Résultats fiche-v3** (20 fiches, toutes relues) : 231 affirmations proposées, **89 conservées** (39 %). Rejets : relecture 91, « ... » 30, nuance supprimée 15, lien de cause 3, citation introuvable 2, format 1.

Compromis : les fiches sont plus sûres mais moins complètes. Méthode renseignée dans 5 fiches sur 20, données/contexte dans 3 ; 4 fiches gardent 2 affirmations ou moins.

Grille v3 : data/audit/J2_audit_fiche-v3.md, **nouvelle graine (11)** pour ne pas mesurer sur les mêmes affirmations que celles qui ont servi à corriger le système.

## Audit T02 de fiche-v3 et version 4 : T02 atteint

**Audit v3** (graine 11) : 33 OUI, 7 PARTIEL (82,5 %). Défaut commun : l'**attribution**. Les passages rapportaient le travail d'un article cité ([24], Adebayo et al. [118], Potash et al. 2017), et la fiche l'attribuait à l'article résumé (« The survey », « The authors »).

**Correction v4** : le relecteur reçoit le texte qui précède la citation (jusqu'à 1 200 caractères, plus la fin du fragment précédent) et une règle d'attribution explicite. Ce texte n'est pas montré au rédacteur : dans un premier essai, il le recopiait comme citation (16 cas, essai conservé dans iche-v4-essai1/).

**Résultats v4** : 197 affirmations proposées, **73 conservées** ; 20 fiches, toutes relues.

**Audit v4** (40 affirmations sur 73, nouvelle graine 23) : **38 OUI, 2 PARTIEL, 0 NON : 95 %. Critère T02 atteint.**

- Les 2 affirmations partielles (n° 18 et 28) ont été reformulées selon l'audit, leurs citations revérifiées, et marquées « corrigé par l'audit humain ». Le score de 95 % est celui mesuré avant correction.
- **Types** (contrôle séparé de T02) : 26/40 jugés corrects. 14 corrections appliquées aux fiches et marquées comme telles. Erreurs principales : opinions classées en résultats (jugements des auteurs), descriptions de méthodes ou de périmètre classées en résultats.
- Verdicts enregistrés : data/audit/J2_verdicts_fiche-v4.json.

### Limites connues à l'issue de J2

- **Complétude faible** : 73 affirmations pour 20 fiches ; 1 fiche vide, 6 fiches avec 2 affirmations ou moins ; méthode renseignée dans 6 fiches, données/contexte dans 4.
- **Typage** : 65 % de types justes sur l'échantillon. Le type « description » doit être admis dans les résultats et limites pour décrire une méthode ou une revue.
- **Rédacteur** : il suit mal la règle d'attribution (une seule affirmation nomme un travail cité) ; la fidélité repose surtout sur le relecteur, qui rejette environ 40 % des propositions.
- **Coût d'itération** : chaque version complète consomme une grande partie du quota journalier gratuit de Groq.
