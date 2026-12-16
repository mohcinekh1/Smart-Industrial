# Simulation solaire — candidat agrégé et atelier électrique

**16 décembre 2026 · Paramètres préparés et calcul numérique exécuté.**

**D85 :** l’[atelier de neuf panneaux](../docs/contracts/SOLAR_PANEL_WORKSHOP.md)
dispose d’un modèle à une diode CEC, d’un couplage série par chaîne, d’une diode
de dérivation équivalente et de la déconnexion en circuit ouvert. Sa topologie
est pédagogique et distincte de PVDAQ. `panel_engine.py` calcule les puissances,
`config/pedagogical_9panels_v1.json` fige les hypothèses et
`references/cec_his_m310ti_full.json` conserve la ligne CEC complète. La page
`/simulation?mode=panels` appelle le worker via Spring.

Seulement les quatre tests principaux de cet atelier :

```powershell
& simulation-service/.venv/Scripts/python.exe -m unittest discover -s simulation-service/tests -p test_panels_principal.py -v
```

**Suite D84 du 16 décembre :** le profil a été revu en cohérence et comparé
à 2 556 intervalles d’août–septembre, sans calage. Le moteur est désormais relié
à la page Simulation via un worker local piloté par Spring, sous accès autorisé
et acceptation expérimentale. [Contrat et résultats](../docs/contracts/SOLAR_SIMULATION.md).
La fidélité de site reste non qualifiée ; les descriptions de D83 ci-dessous
conservent l’étape initiale de préparation.

Ce composant calcule une température de cellule estimée, une puissance DC et une
puissance AC pour une irradiance POA, une température ambiante et un vent de
scénario explicites. Il compare deux conditions avec le même profil matériel.
Il fonctionne hors ligne, dans un environnement indépendant des modèles IA.

Le statut est **UNVALIDATED_PHYSICS_CANDIDATE**. Les contrôles numériques ont réussi ;
la fidélité aux mesures de PVDAQ n’est pas qualifiée. Le calcul agrégé en CLI demande
donc explicitement `--experimental`. Il ne publie aucune mesure, alerte ou
prédiction IA dans la base. Les deux modes sont accessibles dans la page sous
acceptation expérimentale ; cette intégration n’est pas une qualification terrain.

## Fichiers et rôles

| Fichier | Rôle |
|---|---|
| `prepare_parameters.py` | Vérifie l’empreinte des métadonnées PVDAQ et construit le profil reproductible à partir de ces données et de la ligne CEC conservée. |
| `references/cec_his_m310ti.json` | Paramètres CEC du modèle de module, URL, date, empreinte de la source et conflit de technologie identifié. |
| `config/pvdaq2107_candidate_v1.json` | Valeurs, unités, provenance et statut de chaque paramètre ; hypothèses et limites. |
| `engine.py` | Validation des entrées, température NOCT-SAM, puissance PVWatts DC, pertes, conversion AC et comparaison A/B. |
| `run_simulation.py` | Lance un calcul à partir de deux scénarios JSON et conserve le résultat avec profil, versions et empreintes. |
| `review_profile.py` | Vérifie les sources/dérivations et produit, sur demande, la comparaison historique indicative sans ajustement. |
| `bridge.py` | Worker stdin/stdout borné appelé par Spring avec un profil et une empreinte fixés côté serveur. |
| `examples/comparison.json` | Conditions choisies pour l’exemple numérique ; aucune mesure capteur. |
| `tests/test_principal.py` | Cinq tests principaux du calcul ; aucune évaluation de modèle ML. |
| `requirements.txt` | Versions exactes de l’environnement exécuté, dont pvlib 0.16.1. |
| `results/` | Résultat réellement calculé et relevé des vérifications. |
| `reports/PARAMETRES_ET_LIMITES.md` | Synthèse des valeurs disponibles, des hypothèses et de l’exemple calculé. |

## Reproduire depuis la racine du projet

```powershell
# Première installation sur une autre machine :
python -m venv simulation-service/.venv
& simulation-service/.venv/Scripts/python.exe -m pip install -r simulation-service/requirements.txt

# Préparation déterministe du profil, sans nouveau téléchargement :
& simulation-service/.venv/Scripts/python.exe simulation-service/prepare_parameters.py

# Un calcul ; choisir un nouveau nom de sortie à chaque essai :
& simulation-service/.venv/Scripts/python.exe simulation-service/run_simulation.py --scenarios simulation-service/examples/comparison.json --output simulation-service/results/comparison_personnelle_v1.json --experimental

# Seulement les cinq tests principaux, lorsque nécessaire :
& simulation-service/.venv/Scripts/python.exe -m unittest discover -s simulation-service/tests -p test_principal.py -v
```

Les observations sources sont attendues à l’emplacement existant
`ai-service/anomaly/data/raw/2107_system_metadata.json`. Le script exige la
version auditée. Les CSV météo/production et les dates de test des modèles IA
ne sont ni modifiés ni utilisés pour ajuster ce candidat.

## Chaîne de calcul et unités

1. POA en W/m², air en °C et vent en m/s → température de cellule estimée par
   [`pvlib.temperature.noct_sam`](https://pvlib-python.readthedocs.io/en/v0.16.1/reference/generated/pvlib.temperature.noct_sam.html).
2. POA et température de cellule → puissance DC en W par
   [`pvlib.pvsystem.pvwatts_dc`](https://pvlib-python.readthedocs.io/en/v0.16.1/reference/generated/pvlib.pvsystem.pvwatts_dc.html).
3. Application du forfait de pertes DC explicitement indiqué dans le profil.
4. Conversion et écrêtage par
   [`pvlib.inverter.pvwatts`](https://pvlib-python.readthedocs.io/en/v0.16.1/reference/generated/pvlib.inverter.pvwatts.html).
   Le `pdc0` de l’onduleur vaut **limite AC / rendement nominal**, et non la
   puissance nominale DC du champ. Les résultats sont convertis en kW à la sortie.
5. Comparaison : **écart = scénario − référence**. Le pourcentage n’est pas
   défini si la référence vaut zéro. Aucune énergie en kWh n’est calculée à partir
   d’un seul instant sans durée ni profil temporel.

Le modèle est statique, agrégé et simplifié ; il ne constitue pas une implémentation
complète du calcul PVWatts V8, ni une restitution électrique des 24 onduleurs.

## Limites et prochaine unité

Les modules, leurs quantités et les onduleurs sont décrits dans les métadonnées,
mais le câblage par chaîne et les associations modules/onduleurs manquent.
Le profil CEC et PVDAQ ont un conflit de technologie de cellule à résoudre.
Les pertes, la courbe de rendement et la limite AC effectivement appliquées sur
le site restent à qualifier. Le vent du scénario n’est pas une nouvelle mesure.

Le moteur agrégé refuse les entrées supplémentaires prétendant simuler un panneau
ombragé, une déconnexion ou un défaut MPPT. La réduction uniforme de l’irradiance
de toute la centrale se fait en changeant explicitement POA dans le scénario ;
elle ne représente pas une ombre partielle sur un panneau. Aucun résultat de
simulation n’est utilisé comme label de panne ou comme preuve de fiabilité IA.

La qualification indépendante du profil PVDAQ et la revue du protocole de
comparaison restent à effectuer avant toute revendication de fidélité.
Le protocole existant réserve janvier–juillet au calage et août–septembre à la
comparaison ; octobre reste réservé aux essais IA. Les critères de fidélité
doivent être fixés avant l’essai, sans les ajuster aux résultats observés.
