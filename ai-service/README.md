# Service IA solaire

FastAPI charge trois modèles sauvegardés et expose des routes internes appelées par Spring Boot. Les consultations ne réentraînent pas les modèles. Le service vérifie les versions, les empreintes et la qualité des entrées ; il peut s’abstenir quand les données ne satisfont pas le contrat.

| Dossier | Tâche | Artefact |
|---|---|---|
| `anomaly/` | Puissance attendue puis détection de sous-performance PVDAQ avec Isolation Forest | `artifacts/v2/model1_pvdaq2107_v2.joblib` |
| `classification/` | Normal / ombrage sur les expériences PV Réunion avec un arbre de décision | `artifacts/model2_pv_reunion_v1.joblib` |
| `forecast/` | Prévision de la puissance PVDAQ au prochain quart d’heure | `artifacts/model.joblib` |

`app.py` configure FastAPI et la clé interne ; `laboratory.py` orchestre les modèles. `openapi.json` décrit les routes internes. Les préparations, protocoles, évaluations et tests existants sont conservés à côté de chaque modèle.

Le lancement recommandé est le [Compose racine](../compose.yaml). Les dépendances Linux sont fixées dans `../infrastructure/docker/requirements-ai.txt`. Les fichiers `requirements-solar.txt` et `requirements-inference.txt` conservent l’environnement scientifique Windows historique.

Les [données et limites](../docs/DONNEES_ET_MODELES.md) doivent accompagner l’interprétation des résultats. La classification PV Réunion ne diagnostique pas la centrale PVDAQ. Aucune RUL n’est calculée. Les études éoliennes et RUL antérieures sont archivées hors dépôt.
