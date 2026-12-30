# Scripts

Outils ponctuels, lancés depuis `backend/` avec le Python du projet (`.venv\Scripts\python scripts\<nom>.py`). Les commandes courantes sont dans la CLI (`python -m sciforecast.cli --help`).

## Audits et évaluations (J2, J3)

| Script | Rôle |
|---|---|
| `audit_sample.py` | grille d'audit des fiches (J2) |
| `apply_audit_corrections.py` | applique les corrections d'un audit de fiches |
| `eval_critic.py` | compare le relecteur automatique aux verdicts humains (J2) |
| `make_blind_sample.py` | échantillon en aveugle du contrôle 3, à tirer avant la synthèse |
| `make_fidelity_grid.py` | grille du contrôle 2, verdicts automatiques masqués |
| `eval_j3_cases.py` | contrôle 1 : contradictions connues du pilote |
| `eval_j3_control3.py` | contrôle 3 : relations relevées retrouvées ou omises |
| `dev_critic_run3.py`, `dev_nuance_corpus2.py` | mesures de développement, non probantes |
| `show_rejections.py`, `summarize_synthesis.py`, `explore_clusters.py` | lecture d'une synthèse ou d'une fiche |
| `diagnose_quotes.py` | diagnostic des citations introuvables |

## Données et tendances

| Script | Rôle |
|---|---|
| `check_t01.py` | vérifie le critère T01 sur une collecte |
| `count_by_year.py` | nombre de travaux par année dans OpenAlex |
| `session_trends.py` | tendances d'une session (même chose que l'étape « Tendances ») |
| `trends_sensitivity.py` | sensibilité des tendances aux choix de normalisation |

## Exploitation

| Script | Rôle |
|---|---|
| `migrate_qdrant.py`, `compare_qdrant.py` | copie de l'index local vers le serveur Qdrant, et vérification |
| `ha_check.ps1` | test de haute disponibilité des deux orchestrateurs |
| `api_probe.py` | appels de contrôle à l'API |
| `configure_smtp.py` | configuration des e-mails de compte depuis [Configurer-emails.cmd](../../Configurer-emails.cmd) sous Windows |
