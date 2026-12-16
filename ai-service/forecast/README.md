# Modèle solaire 3 — Prévision du prochain quart d’heure

Ce modèle remplace la tâche RUL à la demande du 10 décembre 2026. L’audit RUL est conservé dans `../rul/` ; aucune durée de vie n’est prédite. La nouvelle cible est la puissance AC moyenne réellement mesurée au compteur du site PVDAQ 2107 pendant le prochain intervalle de 15 minutes.

L’émission se place à la fin du dernier intervalle mesuré. Quatre intervalles terminés fournissent les puissances passées, l’irradiance et la température observées, deux variations et le calendrier connu. Aucune météo future, étiquette d’anomalie ou mesure cible n’est une feature. Absences, incohérences, faible irradiance et conditions hors des plages d’apprentissage imposent une abstention.

Le [protocole figé](protocol.json) sépare janvier–juillet pour apprendre, août pour choisir parmi persistance, tendance linéaire, Ridge et Gradient Boosting, puis septembre pour évaluer. Toute fenêtre traversant ces frontières est exclue. Les transformations et bornes sont ajustées sur l’apprentissage seul. Les données 2024 avaient déjà été explorées pour une autre tâche : septembre est une évaluation temporelle de ce protocole, pas un test industriel entièrement inédit ou indépendant du site.

L’audit reproductible couvre 29 371 lignes sans doublon : 9 528 irradiances et 36 températures manquent. Il conserve 7 280 fenêtres d’apprentissage, 1 236 de validation et 1 117 candidates à l’évaluation ; une de ces dernières est hors des bornes d’apprentissage.

Sur les mêmes 1 116 fenêtres évaluables, la MAE est de 26,85 kW pour la persistance, 14,57 kW pour la tendance, 22,66 kW pour Ridge et 14,34 kW pour le Gradient Boosting retenu sur août. Sa RMSE est de 28,36 kW et son biais de +3,91 kW. La réduction de MAE face à la persistance est de 46,61 % ; l’avantage face à la tendance est faible. Ces résultats ne démontrent pas une généralisation à d’autres centrales ni une robustesse à tous les passages nuageux.

La bande affichée utilise le quantile 90 % des erreurs absolues d’août, 27,26 kW. Elle couvre empiriquement 92,29 % des fenêtres évaluées de septembre ; cette couverture n’est pas garantie sur de nouvelles observations. Ce n’est pas un intervalle de confiance industriel calibré.

Reproduction depuis la racine du projet, avec l’environnement scientifique versionné du projet et le CSV PVDAQ qualifié présent :

```powershell
ai-service/.venv/Scripts/python.exe -B ai-service/forecast/train.py --audit-only
ai-service/.venv/Scripts/python.exe -B ai-service/forecast/train.py
ai-service/.venv/Scripts/python.exe -B ai-service/test_all.py
```

`artifacts/audit.json` conserve la qualité et les partitions ; `evaluation.json` les comparaisons ; `evaluation_predictions.csv` les prévisions et mesures ; `model.joblib` le modèle ; `manifest.json` les empreintes, dépendances et versions de code. `runtime.py` vérifie l’artefact, le protocole, les dépendances et le rapport avant chargement. La route FastAPI ne réentraîne jamais. Les tests vérifient les horizons, les valeurs invalides, l’abstention, l’absence de features futures et la reproduction des métriques.
