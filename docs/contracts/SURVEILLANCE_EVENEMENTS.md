# Contrat local des notifications de surveillance — phase 08

## Périmètre et transport

Le navigateur ouvre en lecture seule `GET /api/v1/installations/{site}/equipment/{equipmentId}/sensors/{sensorId}/monitoring/events?sourceId={sourceId}` avec la même session que les API existantes. Le serveur répond en `text/event-stream` : SSE a été choisi pour ce premier flux unidirectionnel serveur → navigateur ; aucune publication client n'est exposée. Le contrat reste local et mono-instance. Références : [EventSource, MDN](https://developer.mozilla.org/en-US/docs/Web/API/EventSource) et [requêtes asynchrones Spring MVC](https://docs.spring.io/spring-framework/reference/web/webmvc/mvc-ann-async.html).

Le serveur vérifie d'abord la session, l'accès à l'installation et la relation entre équipement, capteur et source. Ces droits, le compte, la version des identifiants et la session sont recontrôlés pendant la connexion. La limite locale est de huit flux simultanés ; un neuvième reçoit HTTP 429. Un contexte incorrect donne HTTP 400 ; une session absente donne 401 et un accès interdit 403. Aucun message ne contient de mot de passe.

## Événements

`snapshot_changed` contient `eventId` (empreinte du contenu stable), `entityVersion` (date de la dernière observation ou `null`), `occurredAt` (date de lecture de l'instantané par le serveur), `sourceKind`, `qualityStatus`, `correlationId`, `installationId`, `equipmentId`, `sensorId` et `sourceId`. L'heure de lecture change à chaque contrôle mais ne modifie pas l'empreinte. `entityVersion` est une date de mesure descriptive, pas un compteur transactionnel universel ; elle ne doit pas être utilisée seule comme garantie de versionnement des métadonnées. L'empreinte identifie le contenu de l'instantané, pas un événement physique ni une preuve de publication durable.

La notification ne transporte pas de valeur à appliquer directement : elle demande au client de relire l'instantané REST autorisé. Le client ignore les identifiants identiques consécutifs et les contextes invalides. Un nouvel abonnement ou une reconnexion déclenche aussi une lecture REST, même si la dernière notification est identique. Ce mécanisme évite qu'un ancien événement ou une notification répétée remplace la dernière valeur enregistrée ; il ne rejoue pas l'historique complet des messages manqués.

Le serveur relit au plus toutes les deux secondes par connexion l'état **déjà commis** et envoie `heartbeat` si rien n'a changé. L'absence de signe pendant huit secondes déclenche côté client une déconnexion et une tentative après cinq secondes. En attendant, la lecture HTTP périodique à 15 secondes reste disponible. `access_revoked` ferme le flux et efface l'instantané dans la vue ; un refus 401/403 à la lecture REST produit le même effet. Si la session est perdue lors d'un redémarrage serveur, une nouvelle connexion utilisateur est nécessaire.

## Garanties et limites

Ce flux est une notification d'état, pas une livraison garantie de chaque échantillon. Aucun journal persistant SSE, reprise `Last-Event-ID`, compteur global de version ou synchronisation multi-instance n'est mis en œuvre. Les écritures serveur vers des clients lents utilisent des ressources bornées mais ne sont pas qualifiées pour une exposition publique ou un grand nombre de clients. Les paramètres sont de recette ; les délais, les quotas, TLS, gestion des proxies, durée de session et supervision doivent être validés avant une utilisation industrielle. Les lectures automatiques répétées peuvent entretenir l'activité d'une session HTTP tant que la page reste ouverte ; la politique d'inactivité devra être qualifiée avant production. La date d'une donnée rejouée reste historique même si sa notification arrive maintenant.
