# Scripts

Outils ponctuels, lancés depuis `backend/` avec le Python du projet (`.venv\Scripts\python scripts\<chemin>`). Les commandes courantes sont dans la CLI (`python -m sciforecast.cli --help`).

## Exploitation (racine de `scripts/`)

| Script | Rôle |
|---|---|
| `check_session_results.py` | recette locale d'une session (interface, citations et rapport PDF) |
| `configure_smtp.py` | configuration des e-mails de compte depuis [Configurer-emails.cmd](../../Configurer-emails.cmd) sous Windows |
| `ha_check.ps1` | test de haute disponibilité des deux orchestrateurs |
| `api_probe.py` | appels de contrôle à l'API |
| `migrate_qdrant.py`, `compare_qdrant.py` | copie de l'index local vers le serveur Qdrant, et vérification |

## Audits et évaluations (`scripts/audit/`, jalons J2–J3)

| Script | Rôle |
|---|---|
| `audit/audit_sample.py` | grille d'audit des fiches (J2) |
| `audit/apply_audit_corrections.py` | applique les corrections d'un audit de fiches |
| `audit/eval_critic.py` | compare le relecteur automatique aux verdicts humains (J2) |
| `audit/make_blind_sample.py` | échantillon en aveugle du contrôle 3, à tirer avant la synthèse |
| `audit/make_fidelity_grid.py` | grille du contrôle 2, verdicts automatiques masqués |
| `audit/eval_j3_cases.py` | contrôle 1 : contradictions connues du pilote |
| `audit/eval_j3_control3.py` | contrôle 3 : relations relevées retrouvées ou omises |
| `audit/show_rejections.py`, `audit/summarize_synthesis.py`, `audit/explore_clusters.py` | lecture d'une synthèse ou d'une fiche |
| `audit/diagnose_quotes.py` | diagnostic des citations introuvables |
| `audit/dev_critic_run3.py`, `audit/dev_nuance_corpus2.py` | mesures de développement historiques (non probantes, anciennes références `docs/J3/`) |

## Données et tendances (`scripts/trends/`)

| Script | Rôle |
|---|---|
| `trends/check_t01.py` | vérifie le critère T01 sur une collecte |
| `trends/count_by_year.py` | nombre de travaux par année dans OpenAlex |
| `trends/session_trends.py` | tendances d'une session (même chose que l'étape « Tendances ») |
| `trends/trends_sensitivity.py` | sensibilité des tendances aux choix de normalisation |
