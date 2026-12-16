# Dictionnaire des données P0

**Version 2 implémentée · 3 décembre 2026**

Les types indiqués sont les types PostgreSQL implémentés. « Requis » décrit la présence de la colonne. Les conditions complémentaires précisent quand une valeur facultative devient nécessaire. PK désigne une clé primaire et FK une clé étrangère. Les clés candidates composées servent aux contrôles de contexte décrits dans le [schéma](SCHEMA_P0.md). Avec la table de phase 04, le test 26 compare les noms de chaque colonne à la base réelle : 19 tables, 164 colonnes et 30 FK.

Les références sémantiques, rattachements et configurations sont immuables dès la création, y compris avant utilisation. Les exceptions autorisées pour les noms et activations sont explicites dans la migration V002. Le P0 accepte seulement les unités déjà canoniques ; les nouvelles conversions attendent une règle validée. Les limites locales sont 1 Mio par message, 1 000 points et 256 octets pour l’identifiant de message. [Réalisation et limites](BILAN_PHASE_02.md).

Les identifiants sont des UUID. Les dates utilisent `timestamptz`, avec des instants échangés en UTC. Les codes et noms obligatoires sont non vides. Les suppressions de parents référencés seront protégées. Une désactivation conserve l’historique.

## industrial_domain

Catalogue des domaines métiers et de leur activation.

| Champ | Type | Requis | Signification |
|---|---|---|---|
| id | uuid | Oui | PK du domaine. |
| code | text | Oui | Code stable et unique, candidats SOLAR_PV et WIND. |
| name | text | Oui | Nom d’affichage. |
| active | boolean | Oui | Activation du domaine dans la plateforme. |
| created_at | timestamptz | Oui | Création de la référence. |

Clé primaire `(id)`. Clé unique `(code)`. L’activation d’un domaine dépend de son accord métier.

## installation

Installation rattachée à un domaine, unité principale de consultation et d’accès.

| Champ | Type | Requis | Signification |
|---|---|---|---|
| id | uuid | Oui | PK de l’installation. |
| domain_id | uuid | Oui | Domaine propriétaire. |
| code | text | Oui | Identifiant métier dans ce domaine. |
| name | text | Oui | Nom affiché. |
| time_zone | text | Oui | Fuseau IANA pour la consultation. |
| profile_code | text | Oui | Profil industriel utilisé. |
| profile_version | integer | Oui | Version positive du profil. |
| active | boolean | Oui | Installation activée ou désactivée. |
| created_at | timestamptz | Oui | Date de création. |
| updated_at | timestamptz | Oui | Dernière modification autorisée. |

Clé primaire `(id)`. Clés uniques `(domain_id, code)` et `(id, domain_id)`. Le fuseau doit être reconnu et le profil compatible avec le domaine.

- FK `(domain_id)` → `industrial_domain(id)`.

## equipment_type

Type de matériel propre à un domaine.

| Champ | Type | Requis | Signification |
|---|---|---|---|
| id | uuid | Oui | PK du type. |
| domain_id | uuid | Oui | Domaine du catalogue. |
| code | text | Oui | Code du type dans ce domaine. |
| name | text | Oui | Nom du type. |
| configuration_schema | jsonb | Oui | Schéma des paramètres autorisés, versionné avec le profil. |
| active | boolean | Oui | Disponibilité pour de nouveaux équipements. |
| created_at | timestamptz | Oui | Création du type. |

Clé primaire `(id)`. Clés uniques `(domain_id, code)` et `(id, domain_id)`. Une modification incompatible d’un type utilisé introduit une nouvelle référence.

- FK `(domain_id)` → `industrial_domain(id)`.

## equipment

Matériel enregistré dans une installation.

| Champ | Type | Requis | Signification |
|---|---|---|---|
| id | uuid | Oui | PK de l’équipement. |
| installation_id | uuid | Oui | Installation du matériel. |
| domain_id | uuid | Oui | Contexte contrôlé par les clés composées. |
| equipment_type_id | uuid | Oui | Type de matériel. |
| code | text | Oui | Identifiant métier dans l’installation. |
| name | text | Oui | Nom affiché. |
| external_id | text | Non | Identifiant matériel ou fournisseur documenté. |
| parameters | jsonb | Oui | Paramètres validés selon le type et le profil. |
| active | boolean | Oui | Activation du matériel. |
| created_at | timestamptz | Oui | Création de la référence. |
| updated_at | timestamptz | Oui | Dernière modification autorisée. |

Clé primaire `(id)`. Clés uniques `(installation_id, code)`, `(id, installation_id, domain_id)` et `(id, installation_id)`.

- FK `(installation_id, domain_id)` → `installation(id, domain_id)`.
- FK `(equipment_type_id, domain_id)` → `equipment_type(id, domain_id)`.

## component

Composant facultatif d’un équipement.

| Champ | Type | Requis | Signification |
|---|---|---|---|
| id | uuid | Oui | PK du composant. |
| equipment_id | uuid | Oui | Équipement parent. |
| code | text | Oui | Identifiant dans cet équipement. |
| name | text | Oui | Nom du composant. |
| component_type_code | text | Oui | Type reconnu par le profil de l’équipement. |
| active | boolean | Oui | Activation du composant. |
| created_at | timestamptz | Oui | Création de la référence. |

Clé primaire `(id)`. Clés uniques `(equipment_id, code)` et `(id, equipment_id)`.

- FK `(equipment_id)` → `equipment(id)`.

## measurement_definition

Définition versionnée d’une quantité ou d’un état.

| Champ | Type | Requis | Signification |
|---|---|---|---|
| id | uuid | Oui | PK de cette version de définition. |
| domain_id | uuid | Oui | Domaine applicable. |
| code | text | Oui | Code de la quantité mesurée. |
| version | integer | Oui | Version positive. |
| name | text | Oui | Libellé de la mesure. |
| value_kind | text | Oui | NUMERIC, ENUM ou BOOLEAN. |
| dimension | text | Oui | Dimension ou famille d’état documentée. |
| canonical_unit | text | Non | Obligatoire pour NUMERIC, vide pour ENUM et BOOLEAN. |
| aggregation | text | Oui | INSTANT, MEAN, SUM, MIN, MAX, COUNTER ou SOURCE_REPORTED. |
| allowed_values | jsonb | Non | Liste de codes requise pour ENUM. |
| created_at | timestamptz | Oui | Création de la définition. |

Clé primaire `(id)`. Clés uniques `(domain_id, code, version)` et `(id, domain_id, value_kind)`. Une définition utilisée garde son unité, son type, son agrégation et ses codes.

- FK `(domain_id)` → `industrial_domain(id)`.

## sensor

Canal de mesure associé à un équipement et à une définition.

| Champ | Type | Requis | Signification |
|---|---|---|---|
| id | uuid | Oui | PK du canal interne. |
| installation_id | uuid | Oui | Installation du canal. |
| domain_id | uuid | Oui | Domaine du matériel et de la définition. |
| equipment_id | uuid | Oui | Équipement instrumenté. |
| component_id | uuid | Non | Composant de cet équipement, si connu. |
| measurement_definition_id | uuid | Oui | Définition versionnée. |
| value_kind | text | Oui | Type de valeur contrôlé avec la définition. |
| code | text | Oui | Code du canal dans l’installation. |
| name | text | Oui | Nom affiché. |
| instrument_reference | text | Non | Référence partagée par les canaux d’un même instrument physique. |
| expected_interval_seconds | integer | Non | Cadence positive si elle est documentée. |
| active | boolean | Oui | Activation de l’acquisition. |
| created_at | timestamptz | Oui | Création de la référence. |

Clé primaire `(id)`. Clés uniques `(installation_id, code)`, `(id, installation_id)` et `(id, installation_id, value_kind)`.

- FK `(equipment_id, installation_id, domain_id)` → `equipment(id, installation_id, domain_id)`.
- FK `(component_id, equipment_id)` → `component(id, equipment_id)`.
- FK `(measurement_definition_id, domain_id, value_kind)` → `measurement_definition(id, domain_id, value_kind)`.

Le lien facultatif au composant utilise une contrainte qui s’applique lorsque `component_id` est renseigné. Les autres références sont obligatoires.

## data_source

Configuration versionnée d’une source pour une installation.

| Champ | Type | Requis | Signification |
|---|---|---|---|
| id | uuid | Oui | PK de cette version de source. |
| installation_id | uuid | Oui | Installation alimentée. |
| code | text | Oui | Code de source dans l’installation. |
| configuration_version | integer | Oui | Version positive de configuration. |
| source_kind | text | Oui | PHYSICAL, PUBLIC_DATASET, SIMULATED ou DEMO. |
| generation_method | text | Oui | Méthode de production ou de replay documentée. |
| timestamp_time_zone | text | Oui | Convention horaire des entrées. |
| source_reference | text | Non | Référence fournisseur, dataset ou générateur. |
| dataset_version | text | Non | Version du jeu public, requise pour son replay. |
| license | text | Non | Conditions de réutilisation requises pour PUBLIC_DATASET. |
| metadata | jsonb | Oui | Manifestes, empreintes et conventions nécessaires à la traçabilité. |
| active | boolean | Oui | Réception autorisée depuis cette source. |
| created_at | timestamptz | Oui | Création de la version. |

Clé primaire `(id)`. Clés uniques `(installation_id, code, configuration_version)` et `(id, installation_id)`.

- FK `(installation_id)` → `installation(id)`.

Les associations proposées sont PHYSICAL avec NOT_APPLICABLE, PUBLIC_DATASET avec DATASET_REPLAY, DEMO avec DEMO_FIXTURE et SIMULATED avec PHYSICS_MODEL ou ARTIFICIAL_SIGNAL. Les références et versions sont requises selon l’origine. La configuration reste exempte de secrets de connexion.

## source_channel

Correspondance entre un signal externe et le canal interne qui reçoit ses valeurs.

| Champ | Type | Requis | Signification |
|---|---|---|---|
| id | uuid | Oui | PK du mapping. |
| installation_id | uuid | Oui | Installation commune. |
| data_source_id | uuid | Oui | Version de source. |
| sensor_id | uuid | Oui | Capteur destinataire. |
| external_signal | text | Oui | Code ou colonne dans cette source. |
| source_unit | text | Non | Unité d’entrée requise pour un signal numérique. |
| normalization_rule | text | Non | Référence versionnée d’une conversion validée, si nécessaire. |
| created_at | timestamptz | Oui | Création du mapping. |

Clé primaire `(id)`. Clés uniques `(data_source_id, external_signal)`, `(data_source_id, sensor_id)` et `(id, data_source_id, sensor_id, installation_id)`. Une source associe un seul signal à chacun de ses canaux internes. L’agrégat et la cadence correspondent au canal. Les changements s’accompagnent d’une nouvelle version de source.

- FK `(data_source_id, installation_id)` → `data_source(id, installation_id)`.
- FK `(sensor_id, installation_id)` → `sensor(id, installation_id)`.

## ingestion_receipt

Enregistrement d’un message reçu depuis une source connue.

| Champ | Type | Requis | Signification |
|---|---|---|---|
| id | uuid | Oui | PK du reçu. |
| installation_id | uuid | Oui | Installation de la source. |
| data_source_id | uuid | Oui | Source enregistrée. |
| message_id | text | Oui | Identifiant stable du message dans cette source. |
| payload_sha256 | text | Oui | Empreinte de 64 caractères hexadécimaux des octets reçus. |
| payload_content | bytea | Oui | Octets reçus, soumis aux limites d’admission et de rétention. |
| received_at | timestamptz | Oui | Arrivée du message dans la plateforme. |
| outcome | text | Oui | ACCEPTED ou REJECTED après traitement transactionnel. |
| rejection_code | text | Non | Obligatoire pour REJECTED. |

Clé primaire `(id)`. Clés uniques `(data_source_id, message_id)` et `(id, data_source_id, installation_id)`. Les messages dont la source n’a pas pu être identifiée relèvent du journal de rejet d’entrée et de l’audit approprié.

- FK `(data_source_id, installation_id)` → `data_source(id, installation_id)`.

## sensor_measurement

Observation historique stockée dans une hypertable partitionnée sur `observed_at`.

| Champ | Type | Requis | Signification |
|---|---|---|---|
| source_channel_id | uuid | Oui | Mapping d’origine, première partie de la PK. |
| observed_at | timestamptz | Oui | Instant observé ou début d’intervalle, seconde partie de la PK. |
| interval_end | timestamptz | Non | Fin exclusive d’un intervalle documenté. |
| installation_id | uuid | Oui | Contexte d’accès et de consultation. |
| data_source_id | uuid | Oui | Contexte de provenance. |
| sensor_id | uuid | Oui | Canal interne. |
| ingestion_receipt_id | uuid | Oui | Réception qui a introduit ce point. |
| value_kind | text | Oui | Type prévu par le canal. |
| value_numeric | double precision | Non | Valeur canonique finie pour NUMERIC valide. |
| value_enum | text | Non | Code canonique pour ENUM valide. |
| value_boolean | boolean | Non | Valeur pour BOOLEAN valide. |
| raw_value | jsonb | Non | Représentation reçue, y compris un contenu invalide. |
| source_unit | text | Non | Unité d’entrée conservée pour une valeur numérique reçue. |
| quality_status | text | Oui | VALID, MISSING ou INVALID. |
| quality_reason | text | Non | Motif requis pour MISSING et INVALID. |

Clé primaire `(source_channel_id, observed_at)`. Toutes les parties de clé sont obligatoires. Les valeurs canoniques sont mutuellement exclusives et suivent le type de canal.

- FK `(source_channel_id, data_source_id, sensor_id, installation_id)` → `source_channel(id, data_source_id, sensor_id, installation_id)`.
- FK `(ingestion_receipt_id, data_source_id, installation_id)` → `ingestion_receipt(id, data_source_id, installation_id)`.
- FK `(sensor_id, installation_id, value_kind)` → `sensor(id, installation_id, value_kind)`.

Pour VALID, exactement une valeur canonique correspondant au type est renseignée. Pour MISSING ou INVALID, les trois champs canoniques restent vides et le motif est obligatoire. Un booléen `false` et le nombre `0` sont des valeurs présentes. Les valeurs numériques NaN et infinies sont refusées dans le champ canonique. Un instant d’agrégation se conforme à sa définition, avec `interval_end > observed_at` lorsque la fin existe. La date de réception se retrouve par le reçu.

Une mesure référence un reçu ACCEPTED. Le contrôle transactionnel et sa protection SQL seront vérifiés avec la migration.

## receipt_measurement

Association directe entre une réception ACCEPTED et un point qu’elle contient, y compris si ce point avait déjà été enregistré par un autre message. Introduite par V005.

| Champ | Type | Requis | Signification |
|---|---|---|---|
| ingestion_receipt_id | uuid | Oui | Reçu ayant transporté le point, partie de la clé primaire. |
| data_source_id | uuid | Oui | Source commune au reçu et au canal. |
| installation_id | uuid | Oui | Installation commune au reçu et au canal. |
| source_channel_id | uuid | Oui | Canal d’origine du point, partie de la clé primaire. |
| sensor_id | uuid | Oui | Capteur du canal. |
| observed_at | timestamptz | Oui | Date du point, partie de la clé primaire. |

Deux clés étrangères contrôlent le contexte du reçu et du canal ; un déclencheur vérifie que le point correspondant existe, et que le reçu est ACCEPTED. Ce contrôle par déclencheur évite un échec de restauration TimescaleDB observé avec une clé étrangère classique vers l’hypertable. Un même point peut appartenir à plusieurs reçus, sans duplication de mesure. Pour les données antérieures à V005, seuls les liens vers les reçus ayant initialement introduit les points sont reconstruits ; les liens historiques de rejeu restent non reconstruits.

## sensor_quality_event

Événement qui décrit un problème de qualité ou de réception.

| Champ | Type | Requis | Signification |
|---|---|---|---|
| id | uuid | Oui | PK de l’événement. |
| installation_id | uuid | Oui | Contexte commun. |
| sensor_id | uuid | Oui | Canal concerné. |
| data_source_id | uuid | Non | Source connue lorsque le constat le permet. |
| code | text | Oui | Code du problème selon un dictionnaire contrôlé. |
| started_at | timestamptz | Oui | Début observé du problème. |
| ended_at | timestamptz | Non | Fin connue du problème. |
| detected_at | timestamptz | Oui | Date de détection. |
| rule_version | text | Oui | Version de la règle de constat. |
| evidence | jsonb | Oui | Éléments permettant de vérifier le constat. |

Clé primaire `(id)`. La fin est supérieure ou égale au début lorsqu’elle existe. Un événement conserve sa preuve et sa version. Les motifs possibles comprennent absence de valeur, communication perdue et type invalide, selon la règle effectivement livrée.

- FK `(sensor_id, installation_id)` → `sensor(id, installation_id)`.
- FK `(data_source_id, installation_id)` → `data_source(id, installation_id)`.

## app_user

Compte interne commun aux domaines.

| Champ | Type | Requis | Signification |
|---|---|---|---|
| id | uuid | Oui | PK du compte. |
| normalized_email | text | Oui | Adresse normalisée et unique proposée pour le compte. |
| display_name | text | Oui | Nom affiché. |
| status | text | Oui | ACTIVE ou DISABLED. |
| created_at | timestamptz | Oui | Création du compte. |
| updated_at | timestamptz | Oui | Dernière modification. |

Clé primaire `(id)`. Clé unique `(normalized_email)`. La normalisation proposée retire les espaces périphériques et utilise la casse minuscule. Le choix d’authentification et les règles de compte seront confirmés en phase 04.

## user_credential

Référence d’authentification locale ajoutée en phase 04 ; aucune donnée de connexion en clair n’est stockée.

| Champ | Type | Requis | Signification |
|---|---|---|---|
| user_id | uuid | Oui | Clé primaire et référence du compte. |
| credential_id | uuid | Oui | Identifiant unique généré pour cette référence de connexion. |
| password_hash | text | Oui | Empreinte BCrypt de coût 12, préfixée `{bcrypt}`. |
| password_version | integer | Oui | Version positive du mot de passe, incrémentée à chaque modification. |
| updated_at | timestamptz | Oui | Date de création ou de dernière modification. |

La version permet d’invalider les sessions lors d’un changement. L’identifiant est renouvelé si la référence est supprimée et recréée, afin que les anciennes sessions restent invalides. Aucun compte ni mot de passe par défaut n’est créé par la migration.

## app_role

Rôle avec une portée explicite.

| Champ | Type | Requis | Signification |
|---|---|---|---|
| id | uuid | Oui | PK du rôle. |
| code | text | Oui | Code unique du rôle. |
| name | text | Oui | Nom d’affichage. |
| scope | text | Oui | PLATFORM ou INSTALLATION. |
| created_at | timestamptz | Oui | Création du rôle. |

Clé primaire `(id)`. Clés uniques `(code)` et `(id, scope)`. Les codes candidats et leur portée figurent dans le schéma. Les permissions par action seront fixées en phase 04.

## user_role

Attribution d’un rôle de plateforme à un compte.

| Champ | Type | Requis | Signification |
|---|---|---|---|
| user_id | uuid | Oui | Compte destinataire, partie de la PK. |
| role_id | uuid | Oui | Rôle attribué, partie de la PK. |
| role_scope | text | Oui | Valeur PLATFORM contrôlée avec le rôle. |
| granted_at | timestamptz | Oui | Date d’attribution. |
| revoked_at | timestamptz | Non | Date de révocation. |
| granted_by | uuid | Non | Compte auteur, ou attribution système tracée. |

Clé primaire `(user_id, role_id)`. Une attribution révoquée devient inactive. Sa date de révocation est supérieure ou égale à sa date d’attribution. Un nouvel octroi met à jour les dates et conserve la trace de l’action dans l’audit.

- FK `(user_id)` → `app_user(id)`.
- FK `(role_id, role_scope)` → `app_role(id, scope)`.
- FK `(granted_by)` → `app_user(id)`.

## installation_access

Attribution d’un rôle sur une installation.

| Champ | Type | Requis | Signification |
|---|---|---|---|
| user_id | uuid | Oui | Compte destinataire, partie de la PK. |
| installation_id | uuid | Oui | Installation autorisée, partie de la PK. |
| role_id | uuid | Oui | Rôle local, partie de la PK. |
| role_scope | text | Oui | Valeur INSTALLATION contrôlée avec le rôle. |
| granted_at | timestamptz | Oui | Date d’attribution. |
| revoked_at | timestamptz | Non | Date de révocation. |
| granted_by | uuid | Non | Compte auteur, ou attribution système tracée. |

Clé primaire `(user_id, installation_id, role_id)`. Une date de révocation renseignée est supérieure ou égale à la date d’attribution. Les accès révoqués et les comptes désactivés sont exclus des autorisations effectives par le futur backend.

- FK `(user_id)` → `app_user(id)`.
- FK `(installation_id)` → `installation(id)`.
- FK `(role_id, role_scope)` → `app_role(id, scope)`.
- FK `(granted_by)` → `app_user(id)`.

## audit_event

Trace d’une action ou d’un rejet dans son contexte.

| Champ | Type | Requis | Signification |
|---|---|---|---|
| id | uuid | Oui | PK de l’événement d’audit. |
| installation_id | uuid | Non | Installation concernée, facultative pour une action globale. |
| actor_kind | text | Oui | USER ou SYSTEM. |
| actor_user_id | uuid | Non | Compte auteur requis pour USER. |
| action_code | text | Oui | Action identifiée par un code stable. |
| target_type | text | Oui | Type de ressource concernée. |
| target_reference | jsonb | Oui | Clé de la cible, simple ou composée. |
| occurred_at | timestamptz | Oui | Date de l’action. |
| correlation_id | uuid | Oui | Lien entre les traitements du même contexte. |
| details | jsonb | Oui | Résultat et informations d’explication autorisées. |

Clé primaire `(id)`. L’acteur USER exige un compte. L’acteur SYSTEM utilise une référence de compte vide. La cible reste décrite même après désactivation de la ressource. Les preuves d’audit sont conservées selon une politique à valider.

- FK `(installation_id)` → `installation(id)`.
- FK `(actor_user_id)` → `app_user(id)`.
