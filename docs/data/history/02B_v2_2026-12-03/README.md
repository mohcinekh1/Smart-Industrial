# Phase 02 — Base de données et modèle métier

**Version 2 réalisée et testée · 3 décembre 2026 · Acceptée pour l’ouverture de 03A**

La base locale PostgreSQL/TimescaleDB est créée. Elle conserve les liens entre domaines, installations, équipements, capteurs, sources et observations, avec qualité et provenance. Les tables des utilisateurs et portées de rôles sont présentes ; l’authentification applicative relève de la phase 04.

Le [bilan de phase 02](BILAN_PHASE_02.md) présente les résultats réels et limites. Le [guide local](../../infrastructure/database/README.md) donne les commandes et le rôle de chaque fichier. [EXECUTION_BASE.json](EXECUTION_BASE.json) vérifie la base installée ; [VALIDATION_SQL.json](VALIDATION_SQL.json) contient les 30 scénarios réussis, le plan EXPLAIN, l’extrait PVDAQ et la restauration.

## Comprendre le schéma

```mermaid
flowchart LR
  Domaine["Domaine solaire ou éolien"] --> Installation["Installation"]
  Installation --> Equipement["Équipement"]
  Equipement --> Capteur["Capteur / canal"]
  Capteur --> Mesure["Mesure datée et qualifiée"]
  Source["Source et unité d’origine"] --> Mesure
  Utilisateur["Utilisateur et accès"] --> Installation
```

Une observation de puissance appartient à un capteur, un équipement et une installation. Sa valeur conserve une unité et une date. Le reçu d’ingestion permet de retrouver le message qui l’a apportée.

| Document | Ce qu’il permet de vérifier |
|---|---|
| [Schéma P0](SCHEMA_P0.md) | Les 18 tables, les diagrammes, les liens, le premier flux solaire et les décisions de conception. |
| [Dictionnaire P0](DICTIONNAIRE_P0.md) | Les 159 colonnes, valeurs obligatoires, clés et règles d’intégrité. |
| [Plan de validation](PLAN_VALIDATION_P0.md) | Les critères et leur exécution sur PostgreSQL/TimescaleDB. |
| [Contrôle de conception](CONTROLE_CONCEPTION.json) | Les résultats observés des vérifications documentaires et les empreintes des documents. |

## Choix mis en place

1. Prendre le compteur du site PVDAQ 2107 et les deux signaux météo de la table préparée comme premier périmètre d’ingestion.
2. Conserver une source versionnée et une correspondance explicite entre ses colonnes et les capteurs.
3. Attribuer les accès aux installations individuellement. Préparer séparément le rôle d’administration de la plateforme.
4. Conserver les absences et les invalidités avec leur motif et la preuve reçue.
5. Utiliser une clé temporelle pour les mesures et un registre de reçus pour les rejouements.

Le catalogue réel et le dictionnaire concordent : 18 tables, 159 colonnes et 29 FK. L’ancienne version à 17 tables et ses preuves sont conservées dans [l’archive 02B v1](history/02B_v1_2026-12-03/CONTROLE_CONCEPTION.json) ; la conception initiale reste dans [l’archive 02A](history/02A_2026-12-02/CONTROLE_CONCEPTION.json).

La base `siip` contient seulement les deux domaines et trois rôles de référence. Les fixtures DEMO et l’extrait de 96 intervalles PVDAQ restent dans les bases `siip_test_*`. Les 288 points réels ont été conservés, y compris les absences. Aucun entraînement ni nouvelle préparation scientifique n’a été effectué.

L’accord de passer à la phase 03 accepte le bilan 02 v2 pour cette transition. Les autres phases gardent leurs jalons propres. [Guide de phase 02](../../phases/02_DATABASE_AND_DOMAIN_MODEL.md)
