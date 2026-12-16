# Modèle 1 — Détection de sous-performance photovoltaïque

Le premier cas d’usage porte sur la production AC au compteur de PVDAQ 2107, livraison 2024. Le livrable visé est un signalement **« sous-performance à examiner »** relié à la puissance mesurée, à la puissance attendue et à la qualité des relevés. [Audit sur fichiers](../../docs/multidomaines/06_AUDIT_PVDAQ_2107.md)

La révision du prototype suit le standard ML du projet. L’analyse exploratoire de janvier à septembre 2024 est disponible. Son évaluation précède les choix de préparation et le protocole d’entraînement. [Rapport d’EDA et vérifications](../../docs/multidomaines/08_EDA_MODELE_1_2024.md) · [Ouvrir les quatre graphiques](artifacts/eda_2024/graphiques.html) · [Cadrage](../../docs/multidomaines/07_CADRAGE_MODELE_1_V2.md) · [Standard ML](../../rules/06_AI_AND_DATA_RULES.md#standard-de-développement-ml)

## Qualification des entrées — phase 09C

Le lot du 10 décembre 2026 ajoute un [contrat explicite](data/contracts/pvdaq2107_model1_v1.json) et un [contrôle reproductible](src/qualify_dataset.py) pour le pilote v1, sans réentraînement ni chargement du modèle. Chaque intervalle reçoit un motif de candidature ou d’abstention ; les fenêtres ne traversent ni lacune ni frontière de partition. [Bilan, résultats et limites](../../docs/multidomaines/15_BILAN_PHASE_09C_QUALIFICATION_ENTREES.md).

```powershell
.\ai-service\.venv\Scripts\python.exe ai-service/anomaly/src/qualify_dataset.py
.\ai-service\.venv\Scripts\python.exe -m unittest discover -s ai-service/anomaly/tests -v
```

Depuis la racine du projet, ces commandes produisent `reports/data_qualification_v1/summary.json`, `input_decisions.csv` et `RAPPORT.md`, puis exécutent les tests. Le CSV de décisions reste local et reproductible. Le lot est testé avec 20 tests ; la validité scientifique et l’intégration restent à approuver.

## Fichiers de préparation initiale

| Fichier | Rôle |
|---|---|
| [`data/manifests/pvdaq2107_2024.json`](data/manifests/pvdaq2107_2024.json) | Donne les chemins OEDI, la licence, les empreintes SHA-256, les colonnes et la plage de préparation. |
| [`requirements.txt`](requirements.txt) | Fixe la version et l’empreinte de `tzdata`, utilisé pour traiter les changements d’heure. |
| [`src/prepare_dataset.py`](src/prepare_dataset.py) | Vérifie les fichiers bruts, aligne les trois séries et produit la table et les contrôles de qualité. |
| `data/raw/2107_meter_15m_data_2024.csv` | Mesures de puissance AC en kW au compteur. |
| `data/raw/2107_irradiance_data_2024.csv` | Irradiance dans le plan des panneaux, en W/m², sur la grille de 5 minutes. |
| `data/raw/2107_environment_data_2024.csv` | Température ambiante en °F et observations de vent. Le pilote utilise la température. |
| `data/raw/2107_system_metadata.json` | Décrit le site, ses instruments, les unités et la convention horaire de la source. |
| `data/prepared/pvdaq2107_2024_15min.csv` | Table locale des heures UTC et locales, de la puissance AC, de l’irradiance, de la température en °C et des lacunes. |
| `data/prepared/pvdaq2107_2024_quality.json` | Compte les intervalles complets et les champs manquants et enregistre l’empreinte de la table. |

Les données brutes et les sorties restent locales. Pour restaurer les fichiers bruts dans un autre espace, combiner `source.base_url` avec chaque chemin d’objet du manifeste et placer le fichier obtenu sous son nom dans `data/raw/`.

## Alignement et vérification

La préparation utilise le début d’intervalle indiqué dans les métadonnées et une grille UTC de 15 minutes. Pour une ligne à 12 h, elle associe la puissance et la température horodatées à 12 h avec la moyenne des trois relevés d’irradiance de 12 h, 12 h 05 et 12 h 10. Il faut disposer des trois relevés pour calculer la moyenne. Les mesures manquantes restent vides et leur motif est indiqué.

Sur la plage locale du **1er janvier au 1er novembre 2024**, la table contient **29 371 intervalles**, dont **19 817 complets (67,5 %)**. Les **9 554 autres** restent dans la table. Les vérifications couvrent le changement d’heure, l’alignement UTC, les unités et les lacunes. Une relance a reproduit les sorties à l’octet près. [Dictionnaire OEDI](https://github.com/openEDI/documentation/blob/main/pvdaq.md)

### Refaire la préparation sous PowerShell depuis la racine

```powershell
python -m venv ai-service/.venv
.\ai-service\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r ai-service/anomaly/requirements.txt
.\ai-service\.venv\Scripts\python.exe ai-service/anomaly/src/prepare_dataset.py
```

Python 3.13.3 a été utilisé pour la vérification.

## Dates réservées et premier entraînement

| Rôle | Dates locales de 2024 incluses | Intervalles avant filtrage |
|---|---|---:|
| Apprentissage | 1er janvier au 31 juillet | 20 443 |
| Réglage du seuil | 1er août au 30 septembre | 5 856 |
| Test final réservé | 1er octobre au 1er novembre | 3 072 |

La référence estime la puissance AC médiane à partir de l’irradiance et de la température. Elle a été ajustée uniquement sur 8 053 intervalles complets de janvier à juillet où le compteur enregistrait une production positive. Le seuil d’irradiance de 100 W/m² est un choix de départ du pilote. [Régression de référence](https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.HistGradientBoostingRegressor.html)

Isolation Forest utilise deux valeurs : le déficit relatif sur le dernier quart d’heure et le déficit relatif moyen sur quatre quarts d’heure consécutifs. Une lacune interrompt la fenêtre. Le détecteur a appris sur 6 794 fenêtres présumées normales, retenues parmi les fenêtres en production après exclusion des extrêmes statistiques de l’apprentissage. Le site ne fournit pas de journal d’incidents confirmés. [Isolation Forest](https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.IsolationForest.html)

Le seuil du détecteur a été fixé au 99e percentile des scores d’août et septembre. Les scores égaux au seuil sont retenus lorsque les deux déficits sont positifs. Ce réglage donne 58 fenêtres à examiner sur 2 353 fenêtres utilisables dans cette période. La référence surestime en moyenne la puissance mesurée de 34,88 kW sur les intervalles retenus d’août et septembre.

Les vérifications locales ont confirmé le rechargement de l’artefact, la rupture des fenêtres lors d’une lacune et l’indépendance du test. Un réentraînement sur une copie où les valeurs du test ont été remplacées a produit les mêmes prédictions de contrôle et le même réglage.

| Fichier | Rôle |
|---|---|
| [`data/manifests/splits.json`](data/manifests/splits.json) | Dates, empreinte de la table, paramètres et règles utilisés pour la première expérience. |
| [`src/reference_power.py`](src/reference_power.py) | Entraîne l’estimation de puissance attendue à partir de la météo. |
| [`src/train_detector.py`](src/train_detector.py) | Calcule les déficits, entraîne Isolation Forest, règle le seuil et sauvegarde les deux modèles. |
| [`requirements-model.txt`](requirements-model.txt) | Dépendances et empreintes des paquets utilisés sous Windows x64 avec Python 3.13. |
| `artifacts/model1_pvdaq2107_v1.joblib` | Référence, détecteur et seuil entraînés. À charger uniquement depuis une sortie de confiance avec l’environnement prévu. |
| `artifacts/training_summary.json` | Résultats de l’apprentissage et du réglage, dates, paramètres, versions et empreinte du modèle. |
| [`src/evaluate_detector.py`](src/evaluate_detector.py) | Recharge le modèle sauvegardé, compare les deux méthodes sur le test réservé et écrit les résultats. |
| `artifacts/evaluation_summary.json` | Couverture, seuils, biais et comparaison sur le test. |
| `artifacts/holdout_scores.csv` | Puissance mesurée, puissance attendue, scores et signalements de chaque fenêtre testée. |

### Refaire l’entraînement sous PowerShell depuis la racine

```powershell
.\ai-service\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r ai-service/anomaly/requirements-model.txt
.\ai-service\.venv\Scripts\python.exe ai-service/anomaly/src/train_detector.py
```

## Test final et sauvegarde

Le script réutilise les deux modèles enregistrés, avec leur empreinte vérifiée. Le seuil de la règle simple a été réglé sur août et septembre au même volume qu’Isolation Forest, soit 58 signalements chacun. Son seuil de déficit moyen d’environ 27,9 % est propre à ce pilote. Les résultats suivants portent sur les dates du **1er octobre au 1er novembre 2024**.

| Résultat | Isolation Forest | Règle de déficit persistant |
|---|---:|---:|
| Fenêtres d’une heure évaluées | 1 007 | 1 007 |
| Fenêtres signalées | 49 | 61 |
| Épisodes de fenêtres signalées consécutives | 22 | 22 |

Les deux méthodes signalent **44 fenêtres communes**. Cinq sont propres à Isolation Forest et 17 à la règle simple. Sur les 3 072 intervalles bruts, 1 103 étaient utilisables pour comparer les puissances. Les 1 007 fenêtres évaluées exigent quatre intervalles admissibles consécutifs. La référence surestime la puissance mesurée de **32,13 kW en moyenne** avec une erreur absolue moyenne de **48,50 kW**.

**Conclusion.** Le modèle est testé et sauvegardé comme prototype. Les signalements indiquent des écarts à examiner. Un journal d’incidents indépendant est nécessaire pour mesurer la précision et le rappel et établir si Isolation Forest améliore la détection.

### Refaire le test sous PowerShell depuis la racine

```powershell
.\ai-service\.venv\Scripts\python.exe ai-service/anomaly/src/evaluate_detector.py
```

Le bilan JSON et les scores CSV sont reproductibles. [Phase 09](../../phases/09_AI_DATASET_AND_PREPROCESSING.md) · [Phase 10](../../phases/10_AI_ANOMALY_DETECTION.md)

## Visualiser le test localement

Ouvrir `artifacts/test_modele_1.html` dans un navigateur. Le rapport embarque ses données et le graphique. Survoler les points pour lire les valeurs et sélectionner une zone pour zoomer. La vue montre la puissance mesurée, la puissance attendue et les signalements de chaque méthode. Le second graphique affiche le déficit moyen sur une heure et le seuil de la règle simple.

Le [script de visualisation](src/visualize_test.py) relit le CSV et le bilan JSON du test, contrôle leurs totaux et exporte le rapport. Ce flux sert à consulter les résultats déjà calculés avec Python.

```powershell
.\ai-service\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r ai-service/anomaly/requirements-visualization.txt
.\ai-service\.venv\Scripts\python.exe ai-service/anomaly/src/visualize_test.py
```

[Export HTML interactif Plotly](https://plotly.com/python/interactive-html-export/)

## Archive du Modèle 1

Le ZIP local `artifacts/modele_1_pvdaq2107.zip` contient le modèle entraîné, le rapport HTML, les résultats du test, les manifestes et les dépendances vérifiées pour le chargement sous Windows x64 et Python 3.13. Après extraction, le `README.md` de l’archive indique comment consulter le rapport et charger le modèle.
