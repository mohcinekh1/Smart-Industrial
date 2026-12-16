# Bilan de réalisation — Phase 02, version 2

**3 décembre 2026 · Version 2 acceptée pour l’ouverture de 03A**

## Mise à jour après la revue

Les deux corrections approuvées ont été livrées par [V005](../../infrastructure/database/migrations/V005__receipt_point_links.sql), sans modifier les quatre migrations précédentes. Un conflit de point conserve le statut `CONFLICT` lors du rejeu identique. La table `receipt_measurement` associe chaque reçu accepté aux points nouveaux et réutilisés, sans dupliquer la mesure.

La base du projet contient désormais **18 tables, 159 colonnes, 29 clés étrangères et cinq migrations**. La recette complète réussit **30 scénarios**, dont les quatre nouveaux cas de conflit répété, de liens de reçus, d’annulation de lot et de mise à jour depuis V001–V004. La sauvegarde et la restauration ont été refaites avec les liens, puis le contrôle de point inexistant a été testé sur la base restaurée. Les 288 valeurs PVDAQ ont de nouveau été comparées aux données préparées.

Une première tentative de restauration a échoué avec une clé étrangère vers l’hypertable, alors que les données étaient présentes après `timescaledb_post_restore`. La version finale utilise deux clés étrangères de contexte et un déclencheur vérifiant l’existence du point ; la restauration puis ce contrôle ont réussi. Ce contrôle suppose que l’historique des mesures reste protégé contre la suppression, comme dans la configuration actuelle.

Lors d’une mise à jour d’une base contenant déjà des mesures, V005 reconstruit seulement les liens dont le reçu introducteur est connu. Les éventuels liens historiques vers d’autres reçus ayant rejoué ces points ne sont pas reconstruits automatiquement. L’essai de mise à jour valide ce comportement et la conservation des reçus ; la base `siip` était vide de mesures au moment de la mise à jour.

Le détail actuel figure dans [VALIDATION_SQL.json](VALIDATION_SQL.json) et [EXECUTION_BASE.json](EXECUTION_BASE.json). Le [bilan v1 et ses preuves](history/02B_v1_2026-12-03/BILAN_PHASE_02.md) sont conservés. Les chiffres de la section historique ci-dessous décrivent la v1.

## Résultats historiques de la version 1

La demande de réaliser la phase ouvre les migrations et essais du P0 présenté. La base locale est créée et testée. Cette version couvre le stockage, ses invariants et sa reproductibilité. Le backend Spring, les API, la connexion MQTT et l’intégration des modèles restent dans leurs phases respectives.

## Réalisation et preuves

| Élément | Résultat observé | Preuve |
|---|---|---|
| Environnement réel | Docker Desktop démarré ; PostgreSQL 17.12, TimescaleDB 2.32.2 | [Installation vérifiée](EXECUTION_BASE.json) |
| Schéma | 17 tables métier, 153 colonnes, 27 FK ; une hypertable partitionnée sur `observed_at` | [Migrations SQL](../../infrastructure/database/migrations/) |
| Évolution | Quatre migrations avec SHA-256 ; rejeu sans changement ; modification d’une migration appliquée refusée ; échec de DDL annulé | [Recette SQL](VALIDATION_SQL.json) |
| Cohérence | Mauvais domaine, installation, composant, source et rôle refusés | Tests 02 à 06 |
| Qualité | Zéro, false et absence distingués ; NaN/infini et valeurs canoniques incohérentes refusés ; preuve invalide conservée | Tests 11 à 15, 22 et 23 |
| Transactions | Rejeu identique sans duplication ; conflit audité ; concurrence sur message et point ; annulation d’un lot incomplet | Tests 07 à 10 et 21 |
| Historique | Références sémantiques versionnées et historique protégés ; observation distincte de la réception | Tests 16 et 17 |
| Consultation | Filtre installation, source, capteur et intervalle ; plan EXPLAIN ANALYZE enregistré | Tests 18 et 19 |
| Rejeu PVDAQ réel | 96 intervalles, 288 points comparés aux valeurs du fichier : 252 VALID et 36 MISSING | Test 25 et empreinte du CSV |
| Sauvegarde/restauration | Dump logique restauré dans une seconde base ; comptages et SHA-256 de toutes les lignes des 18 tables, registre technique inclus, identiques ; admission et protections rejouées après restauration | Test 20 |

La recette réussit **26 scénarios** : 24 cas d’intégration et deux vérifications supplémentaires de rejeu réel et restauration. Leur résultat final figure dans [VALIDATION_SQL.json](VALIDATION_SQL.json). Ce nombre décrit les scénarios exécutés, pas une certification industrielle ou un test de charge. Un premier essai a révélé que le test de rollback gardait lui-même le verrou de source avant de lancer sa seconde connexion. Le test a été corrigé pour terminer cette première transaction.

La base applicative `siip` contient seulement les deux domaines et trois rôles de référence. Aucun compte, installation ni mesure de test n’y a été ajouté. WIND est désactivé. Les fixtures et l’extrait public restent dans les bases de recette nommées dans le rapport.

## Précisions par rapport à la conception 02A

- Le comptage documentaire initial indiquait 152 champs. Le dictionnaire et le catalogue SQL en contiennent **153**, avec exactement les mêmes colonnes. Le total est corrigé et un test compare désormais les colonnes documentées à la base réelle. L’ancienne preuve reste archivée avec son résultat d’origine.
- Les références sémantiques sont immuables dès leur création, plutôt qu’après leur première utilisation. Cela évite une course entre une modification et la première admission. Les noms et activations autorisés restent modifiables. Un changement de paramètres ou de mapping crée une nouvelle référence/version.
- Le premier stockage n’exécute que des unités déjà canoniques : `kW`, `W/m2` et `degC` pour l’extrait préparé. Les conversions déjà réalisées dans la préparation PVDAQ ne sont pas répétées en SQL. Une nouvelle conversion devra être spécifiée, testée et versionnée.
- Une fenêtre de partition de sept jours est un réglage initial de développement, pas une durée de rétention validée. Aucune suppression automatique n’est active.
- Les migrations vivent dans `infrastructure/database/`, avant la création du backend. Un exécuteur Python restreint contrôle leurs transactions et empreintes. L’adoption éventuelle de Flyway en phase 03 devra traiter explicitement le registre existant.
- L’admission SQL borne les messages à 1 Mio et 1 000 points. La sérialisation par source simplifie la preuve d’idempotence locale ; son débit devra être mesuré avant une acquisition industrielle.

Le schéma et le dictionnaire initiaux sont conservés avec leur contrôle d’empreintes dans [l’archive 02A](history/02A_2026-12-02/CONTROLE_CONCEPTION.json).

## Limites et prochaine étape

La recette ne couvre pas encore la volumétrie industrielle, la haute disponibilité, le chiffrement réseau, une restauration sur un autre poste, un RPO/RTO garanti ou les permissions HTTP. Le propriétaire SQL local peut administrer les protections ; ce n’est pas le futur compte applicatif. Les profils, paramètres métier, catégories d’événements qualité et autorisations effectives seront validés dans les services correspondants.

Le rejeu d’un jour de PVDAQ vérifie la fidélité du stockage des données déjà préparées. Il ne valide ni la représentativité météorologique, ni les labels d’anomalies, ni les modèles IA. Aucun entraînement n’a été effectué et aucun fichier scientifique n’a été modifié.

Après acceptation de ce bilan, la phase 03A pourra introduire le domaine et les repositories Spring Boot. L’exposition d’API métier protégées dépendra de la phase 04. [Commandes et rôles de chaque fichier](../../infrastructure/database/README.md).

Références techniques vérifiées : [installation officielle TimescaleDB](https://www.tigerdata.com/docs/get-started/choose-your-path/install-timescaledb), [version 2.32.2](https://github.com/timescale/timescaledb/releases/tag/2.32.2), [contraintes PostgreSQL](https://www.postgresql.org/docs/17/ddl-constraints.html) et [sauvegarde/restauration TimescaleDB](https://www.tigerdata.com/docs/deploy/self-hosted/backup-and-restore/logical-backup).
