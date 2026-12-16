# Comptes et rôles — administration locale V1

Périmètre autorisé le 13 décembre 2026 : gestion des comptes/rôles puis vérification
globale sur ordinateur. Aucune inscription publique, nouvelle organisation ou
attribution réelle à une personne n’est déduite de cette implémentation.

## Règles

Seul un compte actif disposant de PLATFORM_ADMIN peut consulter le répertoire et
administrer les autres comptes. Ce rôle ne donne pas les mesures des installations.
Les rôles OPERATOR et MAINTENANCE_MANAGER sont attribués explicitement par
installation solaire active. Une personne peut cumuler les rôles locaux.

L’administrateur crée un compte avec nom, e-mail normalisé et mot de passe choisi,
ainsi qu’une habilitation initiale facultative. Les mots de passe suivent la
politique existante : au moins 12 caractères, au plus 72 octets UTF-8 et BCrypt 12.
Ils ne sont ni renvoyés, ni journalisés, ni intégrés à une empreinte de demande.
Une répétition de création avec la même clé retrouve le compte, sans remplacer
son mot de passe initial. Une demande différente avec cette clé est refusée.

Les changements de nom, de statut, de rôles, la fermeture des sessions et la
réinitialisation du mot de passe exigent une version attendue et un commentaire.
Une modification concurrente retourne 409 sans écraser l’autre décision. Chaque
écriture et sa trace d’audit sont atomiques. Les comptes et attributions sont
conservés ; aucun DELETE n’est exposé. Les e-mails restent fixes dans cette V1.

L’auto-attribution de nouveaux rôles est refusée dans ce premier lot. Un admin ne
peut pas se désactiver ou retirer son propre rôle global par cette interface.
Sa propre fermeture de sessions, sa réinitialisation de mot de passe et ses
révocations locales sont également gérées par un autre administrateur.
Les actions ne doivent pas priver la plateforme de son dernier administrateur
effectif. Les mutations sont sérialisées sous verrou transactionnel et les droits
de l’auteur sont relus après obtention du verrou.

La désactivation et la fermeture des sessions font évoluer une version de session
du compte. Une ancienne session ne redevient pas valide lors d’une réactivation.
La réinitialisation d’un mot de passe incrémente la version de ses identifiants.
Les permissions de rôle sont relues sur chaque action et requête métier.

## Premier administrateur

L’outil console local est conservé, sans route HTTP de bootstrap. Il peut créer le
premier administrateur lorsque aucun rôle PLATFORM_ADMIN n’a encore été créé,
y compris si des comptes de consultation existent. Il ne modifie pas ces comptes
et refuse ensuite toute seconde initialisation. Le propriétaire choisit lui-même
son e-mail et son mot de passe dans un terminal privé ; aucun compte/mot de passe
administrateur par défaut n’est installé dans la base habituelle.

## API

- GET `/api/admin/context` : identité et état d’accès de la personne connectée.
- GET `/api/admin/users?q=&status=&page=0&size=20` : répertoire réservé aux admins.
- POST `/api/admin/users` : compte et rôle initial ; Idempotency-Key obligatoire.
- GET `/api/admin/users/{id}` : identité, rôles courants/passés et historique ciblé.
- POST `/api/admin/users/{id}/profile` : nom affiché.
- POST `/api/admin/users/{id}/status` : ACTIVE ou DISABLED.
- POST `/api/admin/users/{id}/roles` : rôle, installation et attribution/révocation.
- POST `/api/admin/users/{id}/sessions` : fermer les sessions du compte.
- POST `/api/admin/users/{id}/password` : remplacer le mot de passe du compte.
- GET `/api/admin/installations?page=0&size=100` : catalogue solaire administratif,
  sans accès aux mesures.

Toutes les écritures nécessitent session et CSRF. Les listes sont paginées et
bornées à 100 ; la recherche est littérale et limitée à 120 caractères. Les
réponses sont no-store et ne contiennent ni hash, ni mot de passe, ni clé interne.
Les détails d’audit exposés sont limités aux actions de gestion du compte ciblé,
avec au plus 100 événements et un indicateur de troncature. La fiche borne aussi
les attributions à 1 000, avec moreGrants explicite ; les droits serveur ne
dépendent pas de cette limite d’affichage.

Erreurs : 400 demande invalide, 401 session absente/périmée, 403 rôle refusé,
404 compte inconnu, 409 version/identité/clé en conflit ou dernier administrateur,
503 stockage indisponible. La récupération d’un administrateur perdu, les
invitations par e-mail, l’édition d’e-mail et les déploiements réseau restent hors
de ce lot ; le service courant reste local à la machine.


## Vérifications exécutées, 13–14 décembre 2026

| Ensemble | Résultat réel |
|---|---|
| Backend complet | 99 tests, zéro échec et zéro test ignoré ; JAR construit. |
| Frontend complet | 64 tests réussis ; TypeScript et build Vite réussis. |
| Trois modèles et service IA | 66 tests réussis ; chargement, contrats, provenance et abstentions contrôlés. |
| PostgreSQL / TimescaleDB | 31 contrôles réussis, dont comparaison de 288 valeurs publiques et restauration. |
| Schéma courant | 9 migrations, 22 tables métier, 219 colonnes, 41 FK ; dictionnaire exact. |
| Ordinateur 1440 × 1000 | Administration, mesures/monitoring, trois inférences/archives, alertes/maintenance et scène illustrative examinés. |

Les nouveaux tests HTTP vérifient les refus de droits/CSRF, le périmètre local,
l’idempotence sans réinitialisation de secret, la concurrence, le dernier admin,
l’invalidation des cookies, les limites de saisie et le rollback si l’audit échoue.
Les tests de création, rôle et mot de passe utilisent des fixtures isolées ; aucun
compte personnel ni secret réel n’est saisi. Le navigateur vérifie recherche,
fiche, sauvegarde du nom, désactivation/réactivation, audit et rechargement.

V009 a été appliquée après sauvegarde à la base habituelle. Les 1 440 mesures,
comptes, références de connexion et attributions sont comparés avant/après et
préservés. Aucun admin par défaut ni donnée de recette n’est ajouté à cette base.
Le backend est rétabli sur sa base habituelle.

Les preuves techniques locales sont conservées dans
`infrastructure/database/.local/verification-global-20261213-v2.json` et
`account-migration-check-20261213.json`, avec les rapports Maven sous
`backend/target/surefire-reports/`. Les preuves antérieures sont conservées.
[OpenAPI reproductible](../../backend/openapi-accounts.json) ·
[Générateur](../../scripts/generate-openapi-accounts.py).

La recette SQL initiale échouait sur ses anciennes attentes de six migrations et
le dictionnaire P0. Ces contrôles sont corrigés sans affaiblir les contraintes ;
une nouvelle base a passé la suite complète et la restauration. Une phrase
obsolète des équipements et le sélecteur éolien visible ont aussi été corrigés.

Les avertissements restants concernent la taille des bundles et THREE.Clock
déprécié dans la chaîne 3D ; la scène s’affiche. Les tests ne démontrent ni charge
de production ni fiabilité industrielle des modèles. Simulation physique, Twin
synchronisé et déploiement réseau restent futurs. Aucun téléchargement JSON
n’a été retenté et aucune adaptation mobile supplémentaire n’est réalisée.
