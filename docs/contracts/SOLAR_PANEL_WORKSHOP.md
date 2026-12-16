# Atelier électrique : ombrage et déconnexion

**16 décembre 2026 · D85 · simulation pédagogique, photovoltaïque et ordinateur.**

## Périmètre

L’utilisateur demande des effets numériques pour l’ombrage et la désactivation
d’un panneau. Le câblage par module de PVDAQ n’est pas disponible. Un **atelier
distinct de neuf panneaux** est donc défini explicitement ; ses résultats ne
sont jamais multipliés pour prétendre représenter la centrale PVDAQ.

L’onglet « Centrale PVDAQ · météo » conserve le modèle agrégé D84. L’onglet
« Atelier 9 panneaux · ombrage et déconnexion » utilise un autre modèle et une
autre empreinte de profil. Accès direct : `/simulation?mode=panels`.

## Configuration et provenance

- S1 : P1, P2, P3 en série ; S2 : P4, P5, P6 ; S3 : P7, P8, P9.
- Chaque chaîne possède un MPPT idéal indépendant. Les puissances DC s’additionnent
  avant une conversion AC équivalente limitée à **3 kW**.
- Modules : ligne CEC/SAM HiS-M310TI, **310 W nominaux**, soit **2,79 kWc** au total.
  Le fichier complet `simulation-service/references/cec_his_m310ti_full.json`
  conserve les coefficients du modèle à une diode, l’URL et l’empreinte du CSV.
  Le profil contient l’empreinte de cette copie ; elle est vérifiée à chaque appel.
- Le câblage, les MPPT idéaux, la limite AC, le rendement nominal de 96 %,
  les pertes de câblage nulles et une diode équivalente de **0,5 V par module**
  sont des **hypothèses pédagogiques** documentées dans le profil. Ils ne
  décrivent pas les 24 onduleurs ABB du site réel.

Ces choix sont dans `config/pedagogical_9panels_v1.json`. La référence complète
est un nouvel artefact : le profil agrégé et son ancienne référence CEC ne sont
pas remplacés. Le conflit CEC/PVDAQ sur la technologie du matériel installé
reste ouvert pour la qualification du site.

## Entrées et calcul

Entrées météo communes : POA **0–1 400 W/m²**, air **−25 à 45 °C**, vent
**0–50 m/s**. Un panneau peut être ombragé, un panneau peut être déconnecté ;
les deux choix sont indépendants. Atténuation de **0 à 100 %**.

1. Le scénario applique `G_effectif = G_POA × (1 − atténuation/100)` au module
   choisi. L’atténuation est uniforme sur **tout le module**. Le pourcentage
   n’est pas la proportion d’une surface ombragée.
2. NOCT-SAM estime la température des cellules avec l’irradiance effective,
   l’air et le vent. Pour une chaîne ouverte, la température à vide n’est pas
   modélisée : la sortie est explicitement `null`.
3. `pvlib.pvsystem.calcparams_cec` calcule les paramètres électriques par module.
   Pour un courant commun I, la tension d’un module est obtenue par
   `v_from_i`, puis limitée à −0,5 V par sa diode de dérivation équivalente.
   Un module dans le noir est dérivé pour un courant strictement positif.
4. La tension d’une chaîne est la somme des tensions des trois modules.
   La puissance vaut `P(I) = I × somme(V_module(I))`. La recherche du maximum
   est séparée aux courants de court-circuit et aux seuils de conduction des
   diodes ; chaque intervalle et ses frontières sont examinés. Tolérance de
   recherche : `xatol=1e-9 A` ; intervalles inférieurs à `1e-10 A` ignorés.
   Les différentes branches de dérivation sont ainsi prises en compte.
5. **Déconnexion = circuit ouvert** : courant et puissance de la chaîne entière
   sont nuls. Le panneau déconnecté ne signifie pas « un neuvième en moins ».
   Une diode de dérivation ne referme pas un connecteur débranché.
6. Les trois maxima DC sont additionnés ; PVWatts calcule la conversion AC.
   Les W deviennent des kW en sortie. Une contribution négative d’un module
   dérivé représente la dissipation de sa diode.
7. La référence utilise neuf modules sains sous la **même météo**. Écart =
   scénario − référence ; pourcentage `null` si la référence vaut zéro.
   Aucune énergie en kWh n’est calculée sur un instant.

Le statut reste `UNVALIDATED_PHYSICS_CANDIDATE` et le périmètre porte la valeur
`PEDAGOGICAL_NINE_PANEL_ARRAY_NOT_PVDAQ`. Il ne s’agit ni de mesures ni de labels
de panne, et aucun modèle IA n’est entraîné ou appelé.

## API et sécurité

Base : `/api/v1/installations/{site}/simulation/solar/panels`.

- `GET /profile` : configuration, sources, limites et empreinte.
- `POST` : comparaison sous session, droit local, CSRF et acceptation pédagogique.

```json
{
  "weather": {"poa_w_m2": 800, "ambient_temperature_c": 25, "wind_speed_m_s": 1},
  "shadedPanelId": "P1",
  "shadingPercent": 50,
  "disconnectedPanelId": "P4",
  "acceptExperimental": true,
  "profileSha256": "empreinte SHA256 de 64 caracteres obtenue par GET profile"
}
```

Identifiants admis : P1–P9 ou `null`. Sans panneau ombragé, l’atténuation doit
être nulle. Champs inconnus, nombres hors bornes, profil modifié et absence de
droits sont refusés. Codes : 400, 401, 403, 409 et 503 selon la cause.

Le worker existant garde ses limites (deux appels simultanés, entrée 4 Kio,
sortie 64 Kio, vingt secondes, un thread numérique). Les chemins et empreintes
sont fixés côté serveur ; aucun code utilisateur n’est exécuté. Spring relit
l’accès après le calcul. Aucune écriture SQL de mesure, alerte, analyse ou
simulation n’est effectuée.

## Interface et limites

Météo, sélection du module et intensité d’ombrage sont modifiables. Les résultats
montrent la référence, le scénario, l’écart, le courant et la puissance DC des
trois chaînes, puis l’état et la contribution des neuf modules. Une modification
retire le résultat précédent ; « Rétablir tous les panneaux » retire les effets.
La scène 3D identifie P1–P9/S1–S3 et illustre les paramètres courants. Elle ne
calcule pas une géométrie d’ombre et ne synchronise pas un panneau réel.

Non couverts : ombres par cellule ou sous-chaîne, nombre réel de diodes,
points chauds, avalanche et dommages, vieillissement, température à vide,
restrictions matérielles MPPT (tension/courant/démarrage), réseau et dynamique.
L’indépendance idéale des trois MPPT ne décrit pas trois chaînes en parallèle
sur une même entrée. Aucune fidélité sur une centrale réelle n’est revendiquée.

## Vérifications principales et reproduction

Quatre tests numériques ciblés :

1. Champ sain comparé au MPP indépendant d’un module par `singlediode`.
2. Atténuations 50/100 %, chaînes intactes inchangées et maximum confronté à
   un balayage indépendant de **12 001 courants**.
3. Déconnexion, combinaison des effets, absence de double perte et nuit.
4. Identifiants/bornes invalides, non-finis et acceptation explicite.

```powershell
& simulation-service/.venv/Scripts/python.exe -m unittest discover -s simulation-service/tests -p test_panels_principal.py -v
```

Le parcours principal navigateur et les builds sont consignés dans le résultat
versionné `simulation-service/results/panel_checks_2026-12-16_v1.json` après
exécution. Les captures et journaux complets restent hors dépôt, dans le dossier
de visualisation de la session `panel-simulation-20261216/`. Les suites complètes
du projet ne sont pas relancées.

Références : [coefficients CEC](https://pvlib-python.readthedocs.io/en/v0.16.1/reference/generated/pvlib.pvsystem.calcparams_cec.html),
[tension à courant imposé](https://pvlib-python.readthedocs.io/en/v0.16.1/reference/generated/pvlib.pvsystem.v_from_i.html),
[catalogue officiel SAM](https://raw.githubusercontent.com/NatLabRockies/SAM/develop/deploy/libraries/CEC%20Modules.csv).
