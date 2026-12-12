# J6 : intégration, interface, export, Docker (T06)

Date : 2026-12-12.

## Ce qui est livré

- **API FastAPI** (port 8077) : routes du cahier des charges, traitements longs asynchrones et annulables (collecte, puis ingestion, fiches et synthèse), rapport JSON et PDF.
- **Interface React** (port 8078, servie par nginx) : sessions, nouvelle recherche, articles, fiches avec citations, synthèse, tendances et prévision, traitements, téléchargement du rapport PDF.
- **Rapport PDF** : paramètres et sources, corpus, contrôle des preuves, synthèse, tendances, scénarios, limites, fiches, bibliographie. Chaque partie porte son statut de validation.
- **Docker** : `docker compose up -d --build` démarre PostgreSQL, l'API et l'interface, toutes liées à 127.0.0.1.
- **Intégration continue** : `.github/workflows/ci.yml` (tests du backend, compilation de l'interface, construction des images). Elle ne tourne pas encore : le dépôt n'est pas sur GitHub.

## Critère T06

| Exigence | Statut | Preuve |
|---|---|---|
| Erreurs d'API gérées | oui | reprises avec attente sur 429 et 5xx (OpenAlex, Groq, Crossref) ; erreur interne sans trace ni secret (test `test_internal_error_hides_details`) |
| Reprise | oui | ingestion et fiches reprennent là où elles se sont arrêtées ; réponses OpenAlex et Crossref en cache ; l'état des traitements de l'API est en mémoire et perdu au redémarrage (déclaré), les résultats sur disque restent |
| Sécurité des clés | oui | clés dans `.env` (jamais suivi) ; aucun secret dans les 50 commits de l'historique (recherche des valeurs de `.env`, 2026-12-12) ; jeton obligatoire dans Docker ; refus d'écouter hors de 127.0.0.1 sans jeton ; jeton absent des URL et du HTML (test de l'interface) |
| Export | oui | export JSON et CSV du corpus (J1), rapport JSON et PDF |
| Lancement reproductible via Docker | oui | images reconstruites le 2026-12-12 ; test de l'interface sur la stack Docker : 13 contrôles sur 13 |

## Vérifications du 2026-12-12

- Backend : 236 tests passent. Depuis un clone neuf, sans données ni `.env` : 235 passent, 1 est ignoré (il demande les fiches du pilote).
- Interface : `npm run build` passe ; `node e2e/smoke.mjs ..\.env` passe sur la stack Docker (pages, PDF, refus sans jeton, session pilote figée, aucune erreur JavaScript).

## Limites

- Le test de l'interface demande Chrome installé et la stack démarrée : il n'est pas lancé par l'intégration continue.
- L'index Qdrant local ne supporte qu'un processus à la fois.
- Un seul traitement à la fois dans l'API (quotas gratuits).
- `SciForecast_AI_Cahier_des_charges_v1.pdf` est suivi par Git : à retirer avant de rendre le dépôt public s'il ne doit pas être diffusé.
