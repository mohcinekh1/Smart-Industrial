# Schéma P0 — Référentiel et historique des mesures

**Version 2 implémentée · 3 décembre 2026 · Versions précédentes conservées en archive**

Le P0 version 2 comprend 18 tables métier, 159 colonnes et 29 FK. En phase 04, `user_credential` ajoute une table, cinq colonnes et une FK, portant le total à 19 tables, 164 colonnes et 30 FK. La table `receipt_measurement` relie les reçus acceptés à tous leurs points, nouveaux ou déjà présents. Les détails de réalisation, réglages initiaux et limites figurent dans [le bilan SQL](BILAN_PHASE_02.md). Les migrations sont dans [infrastructure/database](../../infrastructure/database/README.md). Les références sémantiques sont immuables dès la création ; noms et activations autorisés restent modifiables.

## 1. Périmètre

Le P0 constitue le premier ensemble de tables utile au stockage traçable. Il regroupe les comptes et droits, les domaines, les installations, les équipements, les capteurs, les sources, les mesures, la qualité et l’audit.

Le référentiel solaire et le référentiel éolien utilisent les mêmes structures. Chaque installation appartient à un seul domaine. Les catalogues de types et de mesures sont spécialisés par domaine. Un compte peut recevoir des droits sur plusieurs installations.

## 2. Tables du P0 implémenté

| Groupe | Tables | Responsabilité |
|---|---|---|
| Identité et accès | `app_user`, `user_credential`, `app_role`, `user_role`, `installation_access` | Comptes, références de connexion hachées, rôle d’administration et droits par installation. |
| Installations et matériel | `industrial_domain`, `installation`, `equipment_type`, `equipment`, `component` | Domaine, installation et rattachement du matériel. |
| Définition des mesures | `measurement_definition`, `sensor` | Quantité mesurée, type, unité canonique et point de mesure. |
| Origine et réception | `data_source`, `source_channel`, `ingestion_receipt`, `receipt_measurement` | Version de source, correspondance des signaux, reçus et liens vers leurs points. |
| Historique et qualité | `sensor_measurement`, `sensor_quality_event`, `audit_event` | Valeurs datées, problèmes de données et actions tracées. |

Deux associations précisent le [P0 de référence](../multidomaines/02_ARCHITECTURE_ET_DONNEES.md). `source_channel` matérialise le lien entre une colonne source et un capteur. `user_role` prépare les rôles de portée plateforme, tandis que `installation_access` conserve les rôles locaux.

## 3. Diagramme du matériel et des observations

```mermaid
erDiagram
  industrial_domain ||--o{ installation : specialise
  industrial_domain ||--o{ equipment_type : catalogue
  industrial_domain ||--o{ measurement_definition : definit
  installation ||--o{ equipment : regroupe
  equipment_type ||--o{ equipment : type
  equipment ||--o{ component : compose
  equipment ||--o{ sensor : instrumente
  component o|--o{ sensor : localise
  measurement_definition ||--o{ sensor : qualifie
  installation ||--o{ data_source : declare
  data_source ||--o{ source_channel : expose
  sensor ||--o{ source_channel : associe
  data_source ||--o{ ingestion_receipt : recoit
  source_channel ||--o{ sensor_measurement : alimente
  ingestion_receipt ||--o{ sensor_measurement : trace
  ingestion_receipt ||--o{ receipt_measurement : contient
  sensor_measurement ||--o{ receipt_measurement : reference
  sensor ||--o{ sensor_quality_event : concerne
  data_source o|--o{ sensor_quality_event : contextualise
```

Un capteur représente un canal d’observation. Une station météo qui mesure deux quantités possède deux canaux. Le composant reste facultatif lorsque la mesure concerne directement l’équipement.

## 4. Diagramme des accès et de l’audit

```mermaid
erDiagram
  app_user ||--o{ user_role : recoit
  app_user ||--o| user_credential : identifiant
  app_role ||--o{ user_role : accorde
  app_user ||--o{ installation_access : dispose
  app_role ||--o{ installation_access : autorise
  installation ||--o{ installation_access : delimite
  app_user o|--o{ audit_event : effectue
  installation o|--o{ audit_event : contextualise
```

Le rôle de portée `PLATFORM` permet de préparer l’administration commune. Les rôles de portée `INSTALLATION` décrivent la responsabilité sur une installation. Les codes candidats sont `PLATFORM_ADMIN`, `MAINTENANCE_MANAGER` et `OPERATOR`. La matrice des actions autorisées sera validée avec la phase 04. Les attributions à une installation restent explicites, y compris pour un compte administrateur qui doit consulter ses mesures.

Les tables de compte préparent un identifiant interne, une adresse normalisée et un état d’activation. Le stockage des moyens d’authentification dépendra du choix validé en phase 04.

## 5. Premier flux solaire proposé

Le premier replay utilise [la table préparée PVDAQ 2107](../../ai-service/anomaly/README.md). Son manifeste conserve les références et empreintes des fichiers d’origine. Chaque ligne est repérée par le début de son intervalle UTC de quinze minutes.

| Équipement et canal proposés | Colonne de la table préparée | Unité reçue et canonique | Interprétation temporelle |
|---|---|---|---|
| Compteur AC du site | `ac_power_kw` | `kW` | Valeur fournie par la série compteur, conservée avec sa convention source. |
| Station météo, irradiance POA | `poa_irradiance_w_m2` | `W/m2` | Moyenne des trois relevés de cinq minutes, disponible si les trois relevés sont présents. |
| Station météo, température ambiante | `ambient_temperature_c` | `degC` | Valeur préparée à partir de la température d’origine en °F. |

L’association source-capteur cite les noms des colonnes préparées. La source versionnée référence aussi le manifeste brut, la conversion de température et l’agrégation d’irradiance déjà réalisées. Une importation ultérieure des fichiers bruts utilisera sa propre version de source et ses conventions d’unité et de cadence.

La mesure compteur porte sur la production du site. La station météo porte les deux autres canaux. Les composants et les onduleurs pourront entrer dans le référentiel lorsque leur configuration et leurs mesures seront reliées. Le profil proposé prépare deux équipements et trois canaux pour ce premier flux.

Pour ce replay, `source_kind=PUBLIC_DATASET` et `generation_method=DATASET_REPLAY`. Les fixtures de l’interface conservent leur origine `DEMO`.

## 6. Cohérence des rattachements

Les clés étrangères composées reprennent le contexte de leurs parents. Les clés candidates correspondantes sont listées dans le dictionnaire.

| Relation contrôlée | Garantie recherchée |
|---|---|
| Équipement vers installation et type | Le type d’équipement appartient au même domaine que l’installation. |
| Capteur vers équipement et définition | Installation, domaine et type de valeur restent cohérents. |
| Capteur vers composant facultatif | Le composant appartient à l’équipement du capteur. |
| Canal source vers source et capteur | La source et le capteur appartiennent à la même installation. |
| Mesure vers canal source, capteur et reçu | La provenance, le capteur, le type de valeur et l’installation concordent. |
| Événement de qualité vers capteur et source facultative | Son contexte reste dans la même installation. |
| Attribution de rôle vers portée | Les rôles de plateforme et d’installation sont attribués dans la relation appropriée. |

Les identifiants de contexte dupliqués à ces endroits servent aux contraintes d’intégrité. Les champs correspondants sont obligatoires. Pour le composant et la source facultatifs, la clé étrangère s’applique lorsque l’identifiant facultatif est fourni.

Les contraintes `CHECK` porteront sur une même ligne. Les relations entre tables seront exprimées par des clés étrangères et des clés uniques. [Contraintes PostgreSQL](https://www.postgresql.org/docs/current/ddl-constraints.html)

## 7. Valeurs, temps et qualité

- `observed_at` représente l’instant observé, ou le début de l’intervalle lorsque la source le définit ainsi. `interval_end` précise sa fin pour une observation agrégée.
- `received_at` appartient au reçu d’ingestion. Il date l’arrivée dans la plateforme. Le replay conserve séparément ces deux temps.
- `value_kind` vaut `NUMERIC`, `ENUM` ou `BOOLEAN`. Une valeur valide occupe exactement la colonne canonique de son type.
- `quality_status` vaut `VALID`, `MISSING` ou `INVALID`. Une valeur zéro reçue reste une valeur numérique valide si elle respecte sa définition.
- Une absence explicite dans le message produit `MISSING` et des champs canoniques vides. Une valeur mal formée peut produire `INVALID`, avec sa représentation brute et un motif.
- Quand aucun message n’a été reçu, le créneau absent est déterminé à la consultation à partir de la cadence attendue. Un événement de qualité peut tracer cette absence. Le reçu d’ingestion représente toujours une réception réelle.

La comparaison entre une valeur catégorielle et la liste de sa définition exige un contrôle d’admission, ainsi qu’une protection SQL à préciser dans la migration. La fin d’intervalle, les types, les valeurs non finies et la présence des motifs seront vérifiés par les contraintes de ligne.

## 8. Déduplication et transactions

Le reçu utilise l’unicité `(data_source_id, message_id)`. L’empreinte SHA-256 est calculée sur les octets du message reçu. Un même identifiant avec un contenu identique permet de retrouver le résultat de réception. Un contenu différent sous le même identifiant produit un conflit traçable.

La clé proposée de la mesure est `(source_channel_id, observed_at)`. Un nouvel identifiant de message qui rejoue le même point se compare donc aussi au point existant. La comparaison inclut les valeurs, la qualité, les unités et l’intervalle. Un point identique est reconnu comme déjà présent. Un point contradictoire exige un conflit explicite, sans remplacement silencieux de l’historique.

Pour une nouvelle réception admise, le reçu et les nouvelles mesures sont écrits dans la même transaction. Une erreur d’écriture annule cet ensemble. Une réception rejetée peut être conservée avec son motif et l’audit du rejet. Le protocole détaillera les reprises concurrentes et les reçus de messages entièrement rejoués.

La migration V005 associe chaque reçu accepté à ses points via `receipt_measurement`, y compris les points déjà enregistrés. La réponse `CONFLICT` est stable au rejeu identique d’un point contradictoire. Les liens de reçus historiques ayant introduit des points sont reconstruits ; les liens de rejeu antérieurs ne sont pas déduits automatiquement.

Les rattachements, les définitions déjà utilisées, les mappings et la configuration d’une source utilisée deviennent immuables. Une évolution s’accompagne d’une nouvelle version et d’identifiants adaptés. Les noms d’affichage et l’état d’activation peuvent évoluer avec audit.

## 9. Organisation temporelle et index implémentés

Seule `sensor_measurement` est une hypertable, partitionnée sur `observed_at`. Ses parents restent des tables PostgreSQL ordinaires. Sa clé contient le temps de partition. [Unicité des hypertables](https://www.tigerdata.com/docs/build/performance-optimization/hypertables-and-unique-indexes), [contraintes TimescaleDB](https://www.tigerdata.com/docs/build/performance-optimization/ensure-data-integrity-with-constraints)

Les index de consultation portent sur `(sensor_id, observed_at DESC)`, `(installation_id, data_source_id, observed_at DESC)` et le reçu référencé. Une consultation borne l’installation, les capteurs et les dates. Le calcul d’un indicateur sélectionne sa version de source. L’intervalle initial de partition vaut sept jours ; la rétention n’est pas fixée par cet intervalle. PostgreSQL 17.12 / TimescaleDB 2.32.2 et les migrations transactionnelles locales sont testés dans [le bilan](BILAN_PHASE_02.md).

Pour l’environnement de développement initial, la proposition conserve les données et les reçus pendant l’étude, avec sauvegarde. Une durée de rétention sera fixée à partir du volume, des besoins de replay et d’audit avant l’activation d’une purge. Le registre de déduplication et les parents des mesures restent cohérents avec cette durée.

## 10. Extensions planifiées

| Priorité | Tables ou objets à introduire | Déclencheur |
|---|---|---|
| P1 | DatasetVersion, AIModel, ModelVersion, AnalysisWindow et AIAnalysis | Premier stockage de résultats IA validé, avec versions des données et du pipeline. |
| P1 | Alert, FaultDiagnosis et MaintenanceIntervention | Réalisation des parcours d’alertes et de maintenance. |
| P2 | SimulationScenario, SimulationRun et résultats typés | Scénario physique validé. |
| P2 | DigitalTwinAsset, TwinAssetVersion et NodeMapping | Mapping d’une scène vers le matériel et les données. |
| Selon le flux | SignalChunk et Artifact | Instrumentation ou source de vibrations brutes haute fréquence. |

Le P0 est créé et testé après autorisation de réaliser la phase. L’acceptation du bilan précède 03A. [Plan et preuves de validation](PLAN_VALIDATION_P0.md).
