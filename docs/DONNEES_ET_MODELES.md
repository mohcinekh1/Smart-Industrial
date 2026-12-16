# Données, modèles et conditions d’utilisation

## Jeu initial

`infrastructure/bootstrap/fixtures/` contient un manifeste et des CSV compressés avec leurs empreintes. Il ne contient ni la table des mots de passe ni les secrets du poste. Le bootstrap crée les identifiants de démonstration avec bcrypt à l’installation.

Le jeu initial comprend 1 440 observations de capteurs historiques, quatre comptes fictifs, un historique d’analyses et des exemples d’alertes et d’interventions. Les compteurs de l’application évoluent avec les actions de l’utilisateur. Ces observations ne décrivent pas 1 440 équipements et ne remplacent pas les fichiers scientifiques complets.

Les variables PVDAQ sont la puissance AC au compteur en kW, l’irradiance dans le plan des panneaux en W/m² et la température ambiante convertie en °C. La puissance et la température sont au pas de 15 minutes ; l’irradiance source au pas de 5 minutes. La préparation exige trois relevés d’irradiance pour un quart d’heure. Les absences sont conservées et peuvent entraîner une abstention.

## Artefacts

| Modèle | Artefact principal | Protocole / évaluation |
|---|---|---|
| M1 | `ai-service/anomaly/artifacts/v2/model1_pvdaq2107_v2.joblib` | Manifeste, `validation.json`, protocole temporel et scripts dans `anomaly/` |
| M2 | `ai-service/classification/artifacts/model2_pv_reunion_v1.joblib` | `training_summary.json`, `evaluation_summary.json`, partitions et manifestes dans `classification/` |
| M3 | `ai-service/forecast/artifacts/model.joblib` | `manifest.json`, `evaluation.json`, `protocol.json` et scripts dans `forecast/` |

Les sources et résultats scientifiques existants restent disponibles. La consultation utilise les modèles sauvegardés et ne lance aucun entraînement. Les dépendances Linux sont fixées dans `infrastructure/docker/requirements-ai.txt` ; les dépendances Windows historiques restent distinctes.

Les fichiers PVDAQ et les tables préparées bornées nécessaires sont inclus. Une reproduction depuis les gros fichiers bruts PV Réunion nécessite un téléchargement séparé depuis la source du manifeste.

## Limites

- **M1 :** l’absence de vérité terrain indépendante sur les pannes empêche d’affirmer une sensibilité industrielle ou un taux de fausses alertes terrain validé. Un signalement indique un écart à examiner.
- **M2 :** le jeu annoté concerne une autre installation. Le gain sur la règle simple ne satisfait pas le seuil fixé par son protocole. La démonstration ne prouve pas un transfert à PVDAQ.
- **M3 :** le test est chronologique sur le même site. L’évaluation sauvegardée donne une MAE de 14,34 kW sur 1 116 fenêtres évaluées. Une fenêtre supplémentaire est hors du domaine d’apprentissage. Ces résultats ne mesurent pas une performance sur un nouveau site.
- **Maintenance :** l’historique initial illustre les états applicatifs ; il ne constitue pas un jeu de pannes réelles ni un apprentissage de durée de vie restante.
- **Simulation :** le calcul agrégé dépend d’hypothèses documentées. L’atelier de neuf panneaux utilise une topologie pédagogique distincte de PVDAQ ; son ombrage et sa déconnexion affectent le calcul sans reproduire une panne réelle de cette centrale.
- **3D :** la géométrie est illustrative. Les mesures du compteur et de la station météo ne décrivent pas l’état individuel de chaque panneau.

## Sources

- [PVDAQ / OEDI](https://data.openei.org/submissions/4568), DOI `10.25984/1846021`, système 2107 ; CC BY 4.0. Chemins, unités et SHA-256 : `ai-service/anomaly/data/manifests/pvdaq2107_2024.json`.
- [PV Réunion](https://zenodo.org/records/7828879), DOI `10.5281/zenodo.7828879` ; CC BY 4.0. Description électrique, météo et annotations : `ai-service/classification/data/manifests/pv_reunion_v3.json`.
- Références physiques et paramètres CEC : `simulation-service/references/`.

Les licences des données restent distinctes de celles des bibliothèques et du code du projet. Aucune licence de redistribution du code n’est ajoutée sans décision de l’auteur.
