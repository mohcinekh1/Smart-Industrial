# Modèle 2 — Fonctionnement normal ou ombrage photovoltaïque

Le prototype apprend à partir des mesures et des étiquettes expérimentales de l’onduleur 1 de PV Réunion. Il traite des fenêtres d’une minute. Une fenêtre de qualité insuffisante ou de faible éclairement entraîne une réponse **indéterminé**. La portée du test hors ligne est une toiture et trois groupes temporels de test. [Audit](../../docs/multidomaines/10_AUDIT_MODELE_2_PV_REUNION.md) · [Protocole](../../docs/multidomaines/11_PROTOCOLE_MODELE_2.md)

## Résultats du test réservé

Les modèles ont appris sur **4 693 minutes de février 2022**. Le choix des seuils et du candidat a utilisé **5 231 minutes de mars**. Le test couvrait **3 894 minutes observées en avril et mai**. Sur ces minutes, **3 266** étaient admissibles et ont reçu une prédiction, dont 2 358 minutes normales et 908 avec ombrage. Les 628 autres se répartissent en 589 à faible éclairement, 38 avec des données insuffisantes et une avec une étiquette mixte ou absente.

| Méthode | Réglage en mars, score équilibré | Test, score équilibré | Fausses alertes sur 2 358 minutes normales | Ombrages reconnus sur 908 minutes |
|---|---:|---:|---:|---:|
| Règle simple | 80,20 % | 89,87 % | 286 | 830 |
| Arbre de décision retenu avant le test | 86,64 % | **90,86 %** | 135 | 795 |
| XGBoost | 87,57 % | 91,76 % | 121 | 804 |

Le score équilibre le rappel des deux classes et donne le même poids aux groupes où chaque classe est présente. L’arbre a été retenu parce que son score de réglage se situait à moins d’un point de celui de XGBoost. Cette règle de sélection était fixée avant l’ouverture du test. La règle simple signale un déficit à partir de 10 % par rapport à une puissance proportionnelle à l’irradiance. Le coefficient appris sur les minutes normales de février est de 1,3214 W par W/m². [Bilan de l’entraînement](artifacts/training_summary.json) · [Bilan et seuils du test](artifacts/evaluation_summary.json)

Deux critères sont atteints pour l’arbre, avec un score équilibré supérieur à 80 % et les deux rappels moyens par groupe au-dessus de 75 %. Le gain sur la règle simple est de **1,00 point**, sous le seuil de **2 points** fixé avant l’essai. XGBoost atteint un gain de **1,89 point** sur ce même test. L’arbre réduit les fausses alertes de 286 à 135. Les ombrages manqués passent de 78 à 113. Pour l’ombre intermittente du 19 avril, il reconnaît **190 minutes sur 273 (69,60 %)**. Sur la variante 3.1, absente de l’apprentissage, il en reconnaît **329 sur 357 (92,16 %)**.

**Décision.** Conserver l’arbre comme prototype testé. Une recommandation de mise en service demande des essais indépendants représentatifs du site cible et un avantage confirmé sur la règle simple. L’étude initiale de couverture avait consulté les dates de test. La sélection des paramètres utilise les périodes de février et de mars. Les variantes d’ombre sont induites par les auteurs et les groupes sont déduits des dates. Ces résultats concernent l’installation et les régimes couverts. [Graphiques interactifs](artifacts/test_modele_2.html) · [Prédictions par minute](artifacts/holdout_predictions.csv)

## Fichiers et reproduction

| Fichier | Contenu |
|---|---|
| [`model2_pv_reunion_v1.joblib`](artifacts/model2_pv_reunion_v1.joblib) | Arbre sélectionné, règle, XGBoost, variables et seuils. Le chargement vérifie l’empreinte de cet artefact local. |
| [`protocole_v1.json`](data/manifests/protocole_v1.json) | Dates, groupes, règles de préparation et objectifs du test. |
| [`requirements-model.txt`](requirements-model.txt) | Dépendances avec versions et empreintes pour Python 3.13 sur Windows x64, dont XGBoost 3.4.1. |
| [`prepare_windows.py`](src/prepare_windows.py) | Rapproche les mesures et la météo et produit les fenêtres de développement ou de test. |
| [`train.py`](src/train.py) | Entraîne sur février, règle les seuils en mars et sauvegarde le candidat. |
| [`evaluate.py`](src/evaluate.py) | Charge le modèle sauvegardé, compare les méthodes sur le test et produit les métriques et graphiques. |
| [`classifier.py`](src/classifier.py) | Contrat des entrées et fonction d’inférence `predict_window` sur un agrégat admissible. |

Depuis la racine, les fichiers sources de l’audit doivent être présents dans `ai-service/classification/data/raw/`. Refaire l’entraînement dans cet ordre permet de préparer les dates de test après le gel du modèle.

```powershell
.\ai-service\.venv\Scripts\python.exe -m pip install --only-binary=:all: --require-hashes -r ai-service/classification/requirements-model.txt
.\ai-service\.venv\Scripts\python.exe -B ai-service/classification/src/prepare_windows.py development
.\ai-service\.venv\Scripts\python.exe -B ai-service/classification/src/train.py
.\ai-service\.venv\Scripts\python.exe -B ai-service/classification/src/prepare_windows.py test
.\ai-service\.venv\Scripts\python.exe -B ai-service/classification/src/evaluate.py
.\ai-service\.venv\Scripts\python.exe -B -m unittest discover -s ai-service/classification/tests -v
```

**Neuf tests ont réussi.** Le rechargement reproduit les scores sauvegardés, l’entraînement relancé avec les seules données de développement reproduit le candidat et les scores de réglage, et les vérifications couvrent les fenêtres invalides, les zéros de puissance et la séparation chronologique. [Tests de l’audit](tests/test_audit.py) · [Tests du modèle](tests/test_classifier.py)
