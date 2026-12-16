# Phase 02 — Conception de la base de données

**02A · Schéma proposé pour validation · 2 décembre 2026**

Cette première étape décrit les tables, leurs liens et les règles à vérifier avant de créer la base. Le premier flux proposé reprend la table photovoltaïque de quinze minutes déjà préparée dans le projet. La même structure accueille des installations éoliennes avec leurs propres équipements, mesures et sources.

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
| [Schéma P0](SCHEMA_P0.md) | Les 17 tables proposées, les diagrammes, les liens, le premier flux solaire et les décisions de conception. |
| [Dictionnaire P0](DICTIONNAIRE_P0.md) | Les champs, types envisagés, valeurs obligatoires, clés et règles d’intégrité. |
| [Plan de validation](PLAN_VALIDATION_P0.md) | Les futurs essais sur PostgreSQL/TimescaleDB et les conditions de passage à la création de la base. |
| [Contrôle de conception](CONTROLE_CONCEPTION.json) | Les résultats observés des vérifications documentaires et les empreintes des documents. |

## Choix à valider

1. Prendre le compteur du site PVDAQ 2107 et les deux signaux météo de la table préparée comme premier périmètre d’ingestion.
2. Conserver une source versionnée et une correspondance explicite entre ses colonnes et les capteurs.
3. Attribuer les accès aux installations individuellement. Préparer séparément le rôle d’administration de la plateforme.
4. Conserver les absences et les invalidités avec leur motif et la preuve reçue.
5. Utiliser une clé temporelle pour les mesures et un registre de reçus pour les rejouements.

Les contrôles documentaires passent sur les 17 tables, 152 champs et 27 références étrangères proposées. Les essais de migrations et d’intégrité sur le moteur SQL font partie de l’étape suivante, après validation du schéma. [Guide de phase 02](../../phases/02_DATABASE_AND_DOMAIN_MODEL.md)
