# Alertes IA et interventions solaires — contrat V1

Ce lot est autorisé le 13 décembre 2026, pour ordinateur. Spring conserve les
décisions humaines ; FastAPI et les modèles restent inchangés.

## Règles métier

Une personne autorisée crée volontairement une alerte depuis une archive M1
`ANOMALY/SUCCEEDED/PVDAQ_SITE` dont `isAnomaly=true`. Un commentaire est obligatoire.
L’alerte concerne le compteur du site, sans attribution inventée à un panneau.
Les abstentions, échecs, fenêtres sans signal, prévisions et expériences PV Réunion
ne créent pas d’alerte de site. Aucun score ne devient une panne confirmée.

Les demandes portant sur la même installation, source, version de modèle et
fenêtre exacte retrouvent la même alerte, même après clôture. Il s’agit de revues
de fenêtres demandées par une personne, pas d’un détecteur continu d’épisodes :
les fenêtres différentes ne sont pas fusionnées automatiquement. Aucune ancienne
analyse n’est convertie automatiquement en alerte.

L’alerte est `OPEN` (à examiner), `ACKNOWLEDGED` (prise en compte), ou `CLOSED`
(clôturée après examen). Acquitter ne prouve ni panne ni résolution. Un responsable
peut clôturer après commentaire, ou rouvrir après commentaire ; la clôture est
administrative et ne prétend pas constater un retour physique à la normale.
Une intervention active empêche la clôture de son alerte.

Le responsable peut créer une intervention à partir d’une alerte non clôturée,
avec objet, description, date prévue et personne affectée ayant un rôle local
actif. L’intervention reste au périmètre du site mesuré. Une seule intervention
active par alerte est admise ; plusieurs interventions successives sont possibles.
Cette V1 relie une intervention à une alerte ; le regroupement de plusieurs
alertes dans une intervention reste futur.

États : `PLANNED` → `IN_PROGRESS` → `COMPLETED`, ou `CANCELLED` par le responsable.
Le technicien affecté peut démarrer et renseigner son compte rendu ; le responsable
valide la fin avec un compte rendu obligatoire. Une intervention terminée ne
clôture jamais automatiquement son alerte. La planification et l’affectation sont
fixées à la création dans ce premier lot ; leur édition ultérieure reste future.

**Correction du 16 décembre 2026 :** la validation conserve un compte rendu déjà
enregistré. Le commentaire du responsable est ajouté séparément à l’historique
avec son auteur ; il ne remplace plus le texte du technicien. Si aucun compte
rendu n’existe encore, le responsable peut toujours renseigner le compte rendu
lors de sa validation, conformément au comportement antérieur. Aucun schéma SQL
ni nouvel état n’est introduit.

## Droits et cohérence

Les rôles locaux OPERATOR et MAINTENANCE_MANAGER lisent, créent une alerte d’examen
et acquittent. Seul MAINTENANCE_MANAGER clôture/rouvre les alertes et planifie,
affecte, annule ou termine les interventions. Un OPERATOR modifie seulement
l’avancement/le compte rendu d’une intervention qui lui est affectée. Le rôle
PLATFORM_ADMIN seul n’accorde aucun accès à une installation.

Tous les POST exigent une session et CSRF. Les écritures utilisent une version
attendue ; une modification concurrente retourne 409 sans écrasement. Les créations
d’intervention utilisent un UUID Idempotency-Key et une empreinte de demande.
Le même UUID avec une autre demande est refusé. Les modifications et leur audit
sont atomiques. Aucun accès SQL ou IA n’est donné au navigateur.

Les listes sont paginées (20, maximum 50), filtrées par statut, ordonnées par
création décroissante. Les fiches retournent l’historique métier filtré, limité
aux 100 derniers événements avec indicateur de troncature. Les dates de mesures
sont distinctes des dates d’action et de planification. Les erreurs ne deviennent
ni liste vide ni valeurs nulles fabriquées. Toutes les réponses sont no-store.

## Routes réalisées dans ce lot

Sous `/api/v1/installations/{site}` :

- GET `/workflow/access` : droits d’action de la personne connectée.
- GET `/alerts?status=&page=0&size=20`, GET `/alerts/{id}`.
- POST `/alerts` : `{analysisId,comment}` ; retrouve une alerte déjà créée.
- POST `/alerts/{id}/actions` : `{action,expectedVersion,comment}` ;
  action ACKNOWLEDGE, CLOSE ou REOPEN.
- GET `/maintenance?status=&alertId=&page=0&size=20`, GET `/maintenance/{id}`.
- GET `/maintenance/assignees` : personnes actives ayant accès à ce site.
- POST `/maintenance` : `{alertId,title,description,assigneeId,scheduledAt}`.
- POST `/maintenance/{id}/actions` : `{action,expectedVersion,comment}` ;
  action START, REPORT, COMPLETE ou CANCEL.

Codes : 400 INVALID_WORKFLOW_REQUEST, 401 session absente, 403 accès/rôle refusé,
404 WORKFLOW_NOT_FOUND, 409 WORKFLOW_CONFLICT, 422 ANALYSIS_NOT_ALERTABLE,
503 WORKFLOW_STORAGE_UNAVAILABLE. Aucun détail SQL ni secret n’est exposé.

Notifications limitées à l’interface ; aucun e-mail/SMS, capteur ou actionneur
n’est ajouté. Les données historiques et résultats expérimentaux restent indiqués.

Le [contrat OpenAPI](../../backend/openapi-workflow.json) couvre huit chemins et
dix opérations. Il est reproductible avec `scripts/generate-openapi-workflow.py`.
V008 ajoute `diagnostic_alert` et `maintenance_intervention`, la contrainte de
contexte vers l’analyse immuable, les clés de déduplication et les index. Les
actions humaines utilisent le journal `audit_event` existant dans la même
transaction ; leur lecture est limitée à la ressource autorisée.

## Recette du 13 décembre 2026

- `scripts/test-backend.ps1` : **87 tests réussis, zéro ignoré**, dont douze nouveaux
  tests HTTP/PostgreSQL : éligibilité, déduplication concurrente, rôles, affectation,
  CSRF, révocation, version concurrente, annulation, pagination, provenance et
  rollback métier lorsque l’audit ne peut pas être enregistré.
- `npm test` : **56 tests réussis**, dont neuf pour le nouveau client. `npm run
  build` et l’assemblage du JAR réussissent. L’avertissement Vite sur les bundles
  volumineux subsiste ; il n’est pas présenté comme une erreur de compilation.
- Les pools de la recette sont bornés à trois connexions, avec une connexion
  inactive minimale, pour rester sous les 40 connexions PostgreSQL locales.
- Navigateur intégré, ordinateur 1440 × 1000 : analyse M1 exécutée réellement sur
  PVDAQ, 1 septembre 2024, fenêtre locale 17:15–18:15 ; création puis acquittement
  de l’alerte, planification par le responsable, démarrage/compte rendu par le
  technicien affecté, validation par le responsable, puis clôture distincte de
  l’alerte. Le retour à l’analyse et le refus de créer une deuxième alerte sur
  la même fenêtre sont vérifiés. Le technicien ne voit pas les actions réservées
  au responsable ; leurs refus serveur sont aussi testés.
- Une réouverture et une seconde planification ont contrôlé la saisie de date
  native, puis l’annulation par le responsable. La date est lue depuis le
  formulaire et validée explicitement en UTC ; une date invalide est refusée
  avant le POST. Les écrans, filtres et états persistent après rechargement ;
  aucune erreur applicative n’est remontée dans la console de cette recette.

La base isolée `siip_test_pvdaq_workflow20261213` conserve une analyse réelle,
une alerte clôturée (version 4), deux interventions (terminée version 3, annulée
version 1) et onze actions auditées. Leurs commentaires portent `[RECETTE]` et ne
déclarent aucun travail ou incident terrain. Les comptes responsable/technicien
sont réservés à cette copie.

La base habituelle `siip_test_pvdaq_2bcb0ba943ac` reçoit V008 après sauvegarde et
recette ; ses 1 440 mesures sont conservées, sans copie des comptes ni actions
de test et sans modification des rôles existants. L’historique d’alertes et de
maintenance y commence vide. Un responsable local doit déjà disposer de son
attribution pour planifier ; l’administration de ces comptes reste séparée.

## Essayer le parcours et limites restantes

Se connecter, sélectionner PVDAQ, ouvrir Diagnostic IA → modèle 1 → 1 septembre
2024 → 17:15–18:15 → lancer → voir l’archive → saisir un motif → créer l’alerte.
Un responsable peut ensuite planifier ; la personne affectée peut renseigner
l’avancement. Ce cas montre un signal expérimental observé, pas une panne connue.

Les regroupements automatiques de fenêtres/épisodes, les alertes de capteurs ou
de communication, la modification d’une affectation/date après création et les
interventions regroupant plusieurs alertes restent futurs. Les listes paginées
sont consultatives : des créations simultanées peuvent déplacer leurs éléments
entre deux pages. Le métier livré ne nécessite aucun nouvel appel IA pour lire
ou traiter une alerte ou une intervention. Aucun entraînement n’est effectué.
Les développements et essais mobiles sont exclus à la demande de l’utilisateur.
