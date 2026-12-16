# Simulation solaire — prévisualisation expérimentale

**16 décembre 2026 · D84/D85 · photovoltaïque, ordinateur et installation PVDAQ autorisée.**

**Évolution D85 :** un [atelier électrique distinct de neuf panneaux](SOLAR_PANEL_WORKSHOP.md)
calcule désormais l’atténuation uniforme sur un module et l’ouverture d’une
chaîne après déconnexion. Un autre modèle et profil sont utilisés ; le calcul
agrégé décrit ci-dessous ne reçoit pas ces paramètres.

La page `/simulation` appelle Spring, qui vérifie l’accès à l’installation puis
exécute le worker Python local. Les valeurs sont des conditions de scénario,
jamais des mesures capteur. Le moteur et ses paramètres sont ceux de D83.
L’intégration demandée par l’utilisateur est une prévisualisation expérimentale,
sans qualification industrielle du profil.

## Revue du profil

`simulation-service/review_profile.py` vérifie les empreintes PVDAQ/CEC, les
quantités de matériel et les dérivations numériques. La revue est
`CONSISTENT_WITH_DECLARED_SOURCES`, avec `field_validated=false`.

La comparaison indicative d’août–septembre 2024 utilise 2 556 des 5 856 créneaux
calendaires, sans ajuster les paramètres. Sont requis : mesures complètes,
irradiance d’au moins 100 W/m², température et vent dans les bornes. Le vent du
fichier météo est converti de mph en m/s et joint sur le même début d’intervalle.
Les faibles puissances positives ou nulles ne sont pas éliminées au motif d’une
panne supposée. Aucune baseline n’est ajustée et aucun mois d’octobre n’est évalué.

Résultats : MAE **41,415 kW**, RMSE **49,334 kW**, biais estimation − mesure
**+19,293 kW**. Les 43,648 % représentent la part du calendrier retenue, avec
nuits et intervalles inadmissibles exclus ; ce n’est pas un taux de disponibilité
de la centrale ou de fiabilité. Sans critères de fidélité acceptés ni confirmation
du matériel et des réglages, aucun GO industriel n’est conclu.
[Relevé reproductible](../../simulation-service/results/profile_review_2026-12-16_v1.json).

## API

- GET `/api/v1/installations/{site}/simulation/solar/profile` : profil relu,
  hypothèses, provenance, empreinte, limites et capacités disponibles.
- POST `/api/v1/installations/{site}/simulation/solar` : comparaison A/B.

Corps de l’exemple réellement exécuté :

```json
{
  "reference": {"poa_w_m2": 800, "ambient_temperature_c": 25, "wind_speed_m_s": 1},
  "scenario": {"poa_w_m2": 600, "ambient_temperature_c": 35, "wind_speed_m_s": 1},
  "acceptExperimental": true,
  "profileSha256": "6fd522077113a68b1374ee9086c425bf873ad78023029d4310d884ea2f4c3888"
}
```

L’empreinte doit être celle du GET courant. Le POST exige une session et le
jeton CSRF fourni par `/api/security/csrf`. OPERATOR ou MAINTENANCE_MANAGER
doivent avoir accès à cette installation ; PLATFORM_ADMIN seul ne suffit pas.
L’accès est relu avant et après le calcul, hors transaction SQL longue.
Les champs non modélisés, les propriétés inconnues, les valeurs hors bornes et
l’absence d’acceptation expérimentale sont refusés.

La réponse contient les deux jeux d’entrées, températures de cellule estimées,
puissances DC avant/après pertes, puissances AC, limite et écrêtage, écart signé,
statut, modèle et empreinte. `delta_ac_kw = scénario − référence` ; le pourcentage
vaut null pour une référence nulle. `energy_kwh` reste null.

Codes : 400 INVALID_SIMULATION_INPUT ; 401 session absente ; 403 accès ou CSRF ;
409 SIMULATION_PROFILE_CHANGED ; 503 SIMULATION_UNAVAILABLE. Les erreurs ne
renvoient ni secret ni chemin local du worker. Toutes les réponses sont no-store.

## Exécution

Spring utilise un `ProcessBuilder` avec exécutable, script, profil et empreinte
configurés côté serveur par `scripts/start-backend-local.ps1`. Aucun chemin ni
code n’est accepté depuis le navigateur. Python est isolé (`-I`), avec entrée
JSON de 4 Kio maximum, sortie de 64 Kio maximum, deux calculs simultanés au plus
par backend et délai de vingt secondes. Un worker en dépassement est arrêté.
Les threads numériques sont bornés à un par processus. Cela borne les appels
locaux ; une isolation système et une qualification de charge en réseau restent
distinctes. Le composant n’écrit ni mesure, ni analyse IA, ni alerte dans la base.

## Interface réalisée

Deux formulaires Référence / Scénario indiquent W/m², °C et m/s. Le bouton
« Lancer la simulation » devient actif après chargement du profil et acceptation
expérimentale. Les résultats montrent trois cartes, des barres comparatives et
un tableau DC/AC/température/écrêtage. Le changement d’une condition efface les
résultats précédents. Chargement, refus et indisponibilité sont explicités.

Depuis D85, les anciens commutateurs uniquement visuels sont remplacés par
l’atelier électrique séparé. Ils n’interviennent pas dans le calcul agrégé.
La scène reste générique, avec ses propres interactions de caméra.
Le calcul ne remplace pas une synchronisation du Twin avec les équipements.

## Contrôles principaux

Build frontend/TypeScript et packaging backend réussis. Aucune suite complète
n’est rejouée. Le parcours Chrome 1440 × 1000, avec vérification de disposition
1366 × 900, contrôle profil, acceptation, valeurs identiques à Python, disparition
du résultat après édition, nuit à 0 kW, refus des entrées invalides/panneau,
CSRF, absence de session et administrateur sans droit local. Quatorze assertions
principales passent ; aucune erreur JavaScript applicative n’est observée.
L’avertissement connu de taille du bundle 3D reste présent.

Les preuves et deux captures sont conservées hors dépôt dans le dossier local
de visualisation de session, sous `simulation-ui-20261216/`. Les comptes et les
1 440 observations sont conservés. La démonstration conserve huit analyses,
deux alertes et trois interventions après les calculs.
