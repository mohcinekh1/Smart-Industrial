# Extensions du dictionnaire — V007 à V009

Référence courante du 13 décembre 2026, à lire avec le dictionnaire P0 conservé.
La recette SQL compare l’union de leurs colonnes au schéma réel. Les anciennes
preuves P0 restent des instantanés. Les données éoliennes historiques ne font pas
partie de la réalisation courante, réservée au photovoltaïque.

## app_user

Colonnes ajoutées par V009 ; les colonnes P0 restent présentes.

| Champ | Type | Signification |
|---|---|---|
| version | integer | Version attendue pour une modification administrative. |
| session_version | integer | Génération des sessions ; avancée lors d’une désactivation, réactivation ou fermeture. |
| created_by | uuid | FK auteur administratif, facultative pour les anciens comptes et le bootstrap. |
| creation_key | uuid | Clé de répétition de la création, unique avec son auteur. |
| creation_fingerprint | text | SHA-256 des seuls champs publics ; aucun dérivé du mot de passe. |

## diagnostic_analysis

Archive immuable d’une exécution, distincte des métriques de validation scientifique.
Les captures sont des objets JSON bornés ; les deux empreintes de capture sont
calculées par PostgreSQL. L’installation est le contexte d’autorisation, pas le
site physique du dataset PV Réunion.

| Champ | Type | Signification |
|---|---|---|
| id | uuid | PK exécution. |
| installation_id | uuid | FK contexte autorisé. |
| requested_by | uuid | FK demandeur. |
| request_key | uuid | Clé de répétition de la demande. |
| request_sha256 | text | Empreinte des paramètres. |
| task | text | ANOMALY, CLASSIFICATION ou FORECAST. |
| status | text | SUCCEEDED, ABSTAINED ou FAILED. |
| input_scope | text | PVDAQ_SITE ou PV_REUNION_EXPERIMENT. |
| data_source_id | uuid | FK composite source/site, absente pour PV Réunion. |
| dataset_reference | text | Référence du dataset réellement utilisé. |
| model_id | text | Identifiant du modèle. |
| model_sha256 | text | Empreinte de l’artefact, obligatoire pour une réussite. |
| scientific_status | text | Conditions et statut scientifique du modèle. |
| reason | text | Motif obligatoire en cas d’abstention ou d’échec. |
| started_at | timestamptz | Début du traitement. |
| recorded_at | timestamptz | Date d’archivage. |
| data_start | timestamptz | Début de la fenêtre observée. |
| data_end | timestamptz | Fin exclusive de la fenêtre. |
| request_payload | jsonb | Paramètres sans secrets, maximum 4 Kio. |
| input_snapshot | jsonb | Entrées figées, maximum 64 Kio. |
| result_snapshot | jsonb | Résultat figé, maximum 64 Kio. |
| input_sha256 | text | Empreinte calculée des entrées. |
| result_sha256 | text | Empreinte calculée du résultat. |
| schema_version | integer | Version du contrat d’archive, actuellement 1. |

## diagnostic_alert

Revue humaine d’une anomalie M1 signalée ; sa provenance ne peut pas être modifiée.

| Champ | Type | Signification |
|---|---|---|
| id | uuid | PK revue. |
| installation_id | uuid | FK site autorisé. |
| analysis_id | uuid | FK composite analyse/site. |
| evidence_key | text | Empreinte de déduplication de la preuve exacte. |
| rule_version | text | Version de la règle d’éligibilité. |
| status | text | OPEN, ACKNOWLEDGED ou CLOSED. |
| created_by | uuid | FK auteur. |
| creation_comment | text | Motif de création, 10 à 2 000 caractères. |
| created_at | timestamptz | Date de création. |
| updated_at | timestamptz | Date de la dernière transition. |
| version | integer | Version optimiste, avance d’une unité. |

## maintenance_intervention

Une seule intervention active par revue ; la fin de l’intervention ne clôture
pas automatiquement la revue et ne démontre pas une réparation physique.

| Champ | Type | Signification |
|---|---|---|
| id | uuid | PK intervention. |
| installation_id | uuid | FK site autorisé. |
| alert_id | uuid | FK composite revue/site. |
| created_by | uuid | FK responsable ayant planifié. |
| request_key | uuid | Clé de répétition de la planification. |
| request_sha256 | text | Empreinte des paramètres. |
| title | text | Objet, 5 à 160 caractères. |
| description | text | Travail prévu, 10 à 3 000 caractères. |
| assignee_id | uuid | FK personne affectée. |
| scheduled_at | timestamptz | Date et heure planifiées en UTC. |
| status | text | PLANNED, IN_PROGRESS, COMPLETED ou CANCELLED. |
| report | text | Compte rendu, nécessaire pour terminer. |
| created_at | timestamptz | Date de planification. |
| updated_at | timestamptz | Date de la dernière transition. |
| version | integer | Version optimiste, avance d’une unité. |
