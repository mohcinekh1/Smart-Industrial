# Schéma et dictionnaires de données

La livraison applique neuf migrations versionnées et utilise 22 tables métier dans le schéma `siip`. Le schéma `siip_meta` conserve les versions des migrations et le marqueur d’initialisation Docker.

- [Dictionnaire initial](DICTIONNAIRE_P0.md) : référentiel, utilisateurs, équipements, mesures, qualité et ingestion.
- [Extensions V007 à V009](DICTIONNAIRE_EXTENSIONS_V009.md) : analyses IA, alertes, interventions et administration des comptes.
- [Schéma P0](SCHEMA_P0.md) : conception du noyau, à lire avec les extensions.
- [Plan de validation SQL](PLAN_VALIDATION_P0.md) : contrôles d’intégrité et de restauration du noyau.

Le catalogue SQL conserve un code WIND inactif pour compatibilité avec ses migrations historiques. La livraison fonctionnelle reste solaire. Les autorisations reposent sur trois rôles, les affectations aux installations et les interventions attribuées.

La [base Docker](../../infrastructure/database/README.md), les [migrations](../../infrastructure/database/migrations/) et l’[architecture actuelle](../ARCHITECTURE.md) décrivent le démarrage et les services. Les anciens bilans et fichiers d’exécution du poste sont archivés hors dépôt.
