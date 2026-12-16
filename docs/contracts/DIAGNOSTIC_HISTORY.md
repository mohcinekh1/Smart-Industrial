# Historique du Diagnostic IA

Le lot conserve les exécutions demandées après son déploiement. Les anciennes
prédictions des fichiers d’évaluation restent des preuves scientifiques séparées.
Aucun réentraînement ni transfert PV Réunion → PVDAQ n’est effectué.

## Enregistrement

Les trois POST existants sous `/api/v1/installations/{site}/diagnostics/pv`
enregistrent automatiquement un résultat, une abstention ou un échec IA contrôlé.
La réponse calculée contient `analysisId`, `recordedAt`, `historyStatus` et
`archivedReplay`. Un échec IA retourne son code HTTP avec l’identifiant de l’archive.
Une panne de stockage retourne `503 ANALYSIS_STORAGE_UNAVAILABLE` : aucun succès
de sauvegarde n’est annoncé. Les requêtes invalides ou interdites ne sont pas
transformées en analyses.

Le frontend fournit `Idempotency-Key`, UUID différent pour chaque exécution
volontaire. Une répétition avec la même clé et la même demande rend l’archive ;
une autre demande avec cette clé rend `409 ANALYSIS_REQUEST_CONFLICT`. La clé est
bornée par utilisateur et installation. Une course concurrente peut calculer deux
fois, mais une contrainte unique conserve une seule archive. Une nouvelle analyse
volontaire reçoit une nouvelle clé. Sans clé, le serveur en attribue une.

L’appel IA ne garde aucune transaction SQL ouverte. La sauvegarde finale est une
transaction courte avec revérification des droits. La réponse et les lectures
revérifient également l’accès. Les lignes sont immuables ; les versions anciennes
restent consultables sans recharger le modèle correspondant.

## Provenance et limites

`installationId` stocké est le contexte d’autorisation. Pour `PV_REUNION_EXPERIMENT`,
la source PVDAQ est nulle : le résultat concerne l’onduleur expérimental Réunion,
pas la centrale sélectionnée. Les modèles 1 et 3 conservent leur source PVDAQ,
les quatre lignes préparées et unités lorsqu’elles sont admissibles. Le modèle 2
conserve minute, mesures et empreinte du jeu fournies par le service qualifié.
Une entrée indisponible ou rejetée reste explicitement absente.

Le statut métier est `SUCCEEDED`, `ABSTAINED` ou `FAILED`. Il ne constitue ni
une criticité industrielle ni une confirmation de panne. La date d’exécution est
distincte de la période observée. L’horizon de prévision reste dans le résultat.
La version de modèle, l’auteur et les empreintes des snapshots sont conservés.
Les snapshots et leurs empreintes SQL ne sont pas modifiables par une route HTTP.

## Consultation

- `GET .../diagnostics/history` : `task`, `status`, `from`, `to`, `cursor`, `size`.
- `GET .../diagnostics/history/{id}` : résultat, entrées et traçabilité archivés.

`from` est inclusif et `to` exclusif, sur l’enregistrement en UTC. `size` vaut 20
par défaut et est borné à 50. Le curseur opaque encode la date précise et l’UUID
du dernier élément ; il ne donne aucun droit supplémentaire. L’ordre est décroissant
sur `(recorded_at, id)`. Les compteurs portent sur les filtres, pas sur la qualité
scientifique du modèle. Les droits locaux actuels de lecture s’appliquent ; un
administrateur global sans attribution locale est refusé. Un identifiant d’une
autre installation n’est pas révélé (`404` après contrôle du contexte).

Les réponses sont `no-store`. L’export JSON relit l’archive avec une session
autorisée ; aucun calcul IA n’est nécessaire pour consulter ou exporter.
La lecture peut donc fonctionner avec FastAPI arrêté. Une interruption du
navigateur n’annule pas nécessairement un calcul serveur déjà engagé : consulter
l’historique avant de relancer après une interruption.

## Vérification locale du 13 décembre 2026

Recette finale : **75 tests backend réussis, zéro ignoré**, dont neuf tests
d’intégration de l’historique sur PostgreSQL ; **47 tests frontend réussis**.
Compilation TypeScript, build Vite et assemblage du JAR réussis. L’avertissement
Vite sur la taille du bundle 3D existant reste présent, sans échec de compilation.

La migration V007 a été appliquée aux bases isolées de recette et à la base
historique habituelle après sauvegarde. Les 1 440 observations de cette dernière
sont conservées. Aucun résultat ancien n’est ajouté rétroactivement à l’historique.

Le parcours navigateur a exécuté réellement les modèles 1, 2 et 3 sur leurs
observations publiques historiques. La base clone `siip_test_pvdaq_history20261213`
conserve cinq exécutions : trois calculées, une abstention de classification et
un échec produit en arrêtant volontairement FastAPI. La liste et les fiches ont
été consultées sans FastAPI, puis les cinq fiches retrouvées après redémarrage de
Spring et reconnexion. Le filtre d’abstention et la fermeture au clavier ont été
contrôlés. Les données de cette recette restent séparées de la base habituelle.

Les tests PostgreSQL couvrent les trois tâches, les entrées, les empreintes,
l’auteur, la distinction des sources, les répétitions et courses concurrentes,
les refus d’accès/CSRF, la révocation pendant le calcul, les filtres, les dates
invalides, la pagination et le refus SQL de modifier/supprimer une archive.
Les tests frontend contrôlent aussi les anciennes versions et les réponses
mal formées. Les rapports exécutables sont dans `backend/target/surefire-reports/`
et les commandes restent `scripts/test-backend.ps1`, `npm test`, `npm run build`.

Le téléchargement JSON n’a pas été confirmé par la recette navigateur :
l’autorisation de téléchargement a été refusée ; aucun contournement n’a été
effectué. La lecture autorisée utilisée par l’export est testée séparément.
Les vérifications et adaptations mobiles supplémentaires sont annulées à la
demande de l’utilisateur ; cette livraison vise l’usage sur ordinateur.

Cette recette vérifie le fonctionnement logiciel. Elle n’ajoute ni évaluation
scientifique indépendante, ni capteur physique, ni workflow d’alertes ou de
maintenance. Les alertes et interventions constituent le prochain lot.
