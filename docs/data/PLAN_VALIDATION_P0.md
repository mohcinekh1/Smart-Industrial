# Validation du P0 — Critères et exécution SQL

**02B v2 · Exécuté sur PostgreSQL 17.12 / TimescaleDB 2.32.2 · 3 décembre 2026**

La phase 04 ajoute ensuite la table `user_credential` et un scénario SQL ; la recette actuelle contient 31 scénarios et 19 tables. Le texte ci-dessous conserve le bilan du P0 version 2. [Résultats actuels](VALIDATION_SQL.json).

Les critères initialement proposés sont exécutés dans [validate.py](../../infrastructure/database/validate.py). La recette réussit 30 scénarios : 28 cas d’intégration et deux essais de rejeu réel et de restauration. Les tests 27 à 30 couvrent les deux corrections, l’atomicité et la mise à jour d’une base V1 peuplée. Le détail observé, les versions et le plan d’exécution sont dans [VALIDATION_SQL.json](VALIDATION_SQL.json). Le passage à la phase 03 attend l’acceptation du [bilan](BILAN_PHASE_02.md).

## Livrables de conception

Le [schéma](SCHEMA_P0.md) couvre le P0 et situe les extensions. Le [dictionnaire](DICTIONNAIRE_P0.md) définit les champs, clés et références. Cette étape prépare la validation du premier flux solaire, de ses trois canaux et de l’organisation des accès.

## Contrôles documentaires exécutés

- Correspondance entre les tables du dictionnaire et les entités des diagrammes.
- Existence des colonnes citées dans les clés primaires et étrangères.
- Compatibilité des types des colonnes liées, et présence d’une clé candidate pour chaque cible.
- Présence du temps de partition dans la clé de la future hypertable.
- Accord des trois mappings solaires avec les colonnes et unités de la table préparée.
- Liens locaux vers les guides, les manifestes et les preuves existantes.

Les contrôles portent sur 18 tables, 159 champs et 29 références étrangères. Le test 26 compare chaque colonne du dictionnaire au catalogue SQL réel. L’ancienne version à 17 tables et ses preuves sont conservées dans [l’archive 02B v1](history/02B_v1_2026-12-03/CONTROLE_CONCEPTION.json). Le contrôle documentaire initial est conservé dans [l’archive 02A](history/02A_2026-12-02/CONTROLE_CONCEPTION.json).

## Essais SQL exécutés

Les cas ci-dessous ont été exécutés sur des bases de recette séparées PostgreSQL/TimescaleDB, aux versions figées dans Compose. Les fixtures logicielles DEMO et l’extrait public PVDAQ gardent leurs provenances distinctes. Le tableau conserve les attendus ; le rapport JSON donne les résultats observés.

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

## Décisions prises lors de la création

PostgreSQL 17.12 / TimescaleDB 2.32.2, image figée par digest ; migrations SQL transactionnelles avec SHA-256 et verrou ; messages limités à 1 Mio / 1 000 points ; références sémantiques immuables dès création. Les gardes des catégories, unités et reçus sont livrées. Le plan de requête bornée est conservé. L’intervalle de partition initial est de sept jours. La rétention de production et la capacité industrielle restent à définir ; aucune purge automatique n’est active.

Le moteur Docker Desktop a été démarré pendant cette étape. Les migrations et tests ont été exécutés sur une vraie instance locale, avec bases de recette séparées.

## Point de validation

L’accord de réaliser la phase autorise les migrations du P0. Valider maintenant le bilan de réalisation ouvre 03A, sans anticiper l’exposition d’API protégées ou les autres phases. [Guide de phase 02](../../phases/02_DATABASE_AND_DOMAIN_MODEL.md)
