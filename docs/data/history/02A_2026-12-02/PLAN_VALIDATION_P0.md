# Validation du P0 et préparation de la suite de la phase 02

**02A · Proposition à valider avant migrations · 2 décembre 2026**

## Livrables de conception

Le [schéma](SCHEMA_P0.md) couvre le P0 et situe les extensions. Le [dictionnaire](DICTIONNAIRE_P0.md) définit les champs, clés et références. Cette étape prépare la validation du premier flux solaire, de ses trois canaux et de l’organisation des accès.

## Contrôles documentaires exécutés

- Correspondance entre les tables du dictionnaire et les entités des diagrammes.
- Existence des colonnes citées dans les clés primaires et étrangères.
- Compatibilité des types des colonnes liées, et présence d’une clé candidate pour chaque cible.
- Présence du temps de partition dans la clé de la future hypertable.
- Accord des trois mappings solaires avec les colonnes et unités de la table préparée.
- Liens locaux vers les guides, les manifestes et les preuves existantes.

Les contrôles passent sur 17 tables, 152 champs et 27 références étrangères. Les trois colonnes du premier flux existent dans la table préparée. Les résultats et empreintes sont enregistrés dans [le contrôle de conception](CONTROLE_CONCEPTION.json). Ces vérifications portent sur les documents et le contrat envisagé.

## Essais SQL à réaliser après accord

Les cas ci-dessous seront exécutés sur une instance jetable PostgreSQL/TimescaleDB dont les versions seront figées. Les jeux d’essai seront identifiés comme fixtures de validation logicielle.

| Cas | Résultat attendu |
|---|---|
| Première application des migrations, puis relance de l’outil | Schéma identique et migrations appliquées une fois. |
| Équipement d’un domaine associé au type d’un autre domaine | Rejet par les clés étrangères composées. |
| Capteur associé au composant d’un autre équipement | Rejet du rattachement. |
| Source et capteur de deux installations différentes | Rejet du mapping. |
| Mesure dont le reçu, la source ou le capteur changent d’installation | Rejet par les contraintes de contexte. |
| Rôle de plateforme dans un accès local, ou rôle local dans user_role | Rejet par le contrôle de portée. |
| Deux réceptions simultanées du même message | Une seule création de reçu et de points. L’autre requête retrouve le résultat. |
| Même identifiant de message avec des octets différents | Conflit identifié et audit du rejet. |
| Nouvel identifiant de message avec un point déjà reçu | Comparaison du point, reconnaissance du replay identique ou conflit explicite. |
| Panne entre reçu et mesure | Annulation de la transaction d’admission. |
| Mesure absente, valeur zéro et booléen false | Absence explicitement qualifiée. Zéro et false conservés comme valeurs présentes. |
| Deux champs canoniques, type incorrect, NaN ou infini | Rejet de la ligne canonique incohérente. |
| Unité numérique différente du mapping sans conversion autorisée | Motif d’invalidité et preuve source conservés. La valeur canonique reste vide. |
| Code ENUM extérieur à sa définition | Rejet à l’admission et par la protection SQL retenue. |
| Mesure rattachée à un reçu REJECTED | Rejet de l’association. |
| Réception tardive d’une ancienne observation | Temps d’observation conservé et date de réception distincte. |
| Modification du rattachement ou de la définition d’un canal utilisé | Rejet de la mutation incompatible. Nouvelle référence proposée. |
| Requête bornée sur une installation et une période | Résultat limité au contexte demandé et plan d’exécution examiné. |
| Deux versions de source pour un même capteur | Chaque consultation quantitative sélectionne son origine et sa version. |
| Sauvegarde puis restauration dans une seconde base jetable | Comptages, clés, qualité et provenance retrouvés. |

Les vérifications d’authentification et d’autorisation HTTP seront réalisées avec les phases 03 et 04. Les essais de la phase 02 démontreront les contraintes du stockage.

## Points à régler avec la création de la base

Choisir et figer la combinaison PostgreSQL/TimescaleDB, l’outil de migrations et la configuration locale. Préparer les limites de message et la rétention des reçus. Définir les protections SQL des valeurs catégorielles, du statut d’un reçu et de l’immuabilité des références utilisées. Mesurer le besoin d’index et de partitions sur le premier replay.

Le diagnostic 01A a relevé un moteur Docker Desktop inaccessible. Sa disponibilité sera revérifiée lors de la préparation de l’instance de test. La conception du P0 peut être examinée à partir des documents présents.

## Point de validation

Valider le périmètre, les tables et le dictionnaire de 02A ouvre l’étape des migrations et des essais SQL de la phase 02. Le bilan des migrations précédera à son tour le passage à la phase 03. [Guide de phase 02](../../phases/02_DATABASE_AND_DOMAIN_MODEL.md)
