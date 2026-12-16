# Rapport de supervision photovoltaïque — V1

14 décembre 2026 · Lecture des mesures existantes, ordinateur uniquement.

## Parcours et périmètre

Dashboard historique connecté → **Rapport de supervision** ouvre
`/dashboard/connected/report?from=2024-10-21&to=2024-10-21`.
Les deux sélecteurs couvrent les journées du 20 au 22 octobre 2024 incluses,
soit au maximum 288 créneaux de 15 minutes. Aucune nouvelle rubrique du menu.
Une date hors extrait ou une fin antérieure au début est refusée.

Les API Spring existantes fournissent installation, équipements, capteurs,
sources et observations sous session/habilitation. Les lectures sont sans cache
navigateur ; la permission est relue après le lot, notamment avant l’impression
demandée par le bouton. Un refus efface le bilan en cours de l’interface. Aucune
nouvelle route backend, migration, donnée, inférence ou écriture métier.

La lecture est bornée à l’installation publique qualifiée, à sa source
`pvdaq-2107-prepared-2024`, aux trois canaux/unité/agrégation/provenance attendus.
Les canaux et journées doivent partager identifiant, version et fuseau de source.
La pagination incomplète, les doublons et les intervalles incohérents restent
refusés par l’assembleur commun du Dashboard. Les appels successifs ne constituent
pas un instantané SQL transactionnel ; cette limite est inscrite dans le rapport.

## Calculs et qualité

- Énergie estimée : `somme(puissances AC VALID) × 0,25 h`, sur les créneaux
  effectivement disponibles. Sans puissance valide, résultat absent et jamais zéro.
- Pic AC et POA : maxima des valeurs valides. Température moyenne : moyenne des
  valeurs valides, sur un pas constant. Les zéros valides sont conservés.
- Couverture commune : nombre de créneaux disposant des trois mesures valides,
  divisé par le nombre attendu de créneaux de la période.
- Comptages distincts par canal : VALID, MISSING, INVALID, et absence de ligne
  reçue. La grille de temps est attendue ; elle ne crée aucune mesure.

L’énergie reste une estimation, car la puissance AC conserve SOURCE_REPORTED.
Les lacunes ne sont ni interpolées ni extrapolées ; le rapport ne revendique
pas une mesure d’énergie certifiée, un PR, un rendement ni une disponibilité
technique. Une bonne couverture ne prouve pas le bon état de la centrale.

## Présentation et impression

Bilan global, détail quotidien, qualité, méthode et traçabilité : dates locales,
fuseau du site UTC−7 sur la période, préparation UTC selon l’horloge du navigateur, identifiants installation
et source, version de configuration, provenance PUBLIC_DATASET/DATASET_REPLAY,
NREL/OEDI, DOI et licence CC BY 4.0. Les fixtures DEMO ne sont pas utilisées.

Le bouton **Actualiser et imprimer / PDF** relit les données avant l’appel
`window.print()`. La feuille de style d’impression prépare un A4 portrait et
masque la navigation et les commandes. L’utilisateur choisit l’imprimante ou
« Enregistrer au format PDF ». Aucun succès de sauvegarde du fichier n’est
déclaré par l’application : la destination et l’annulation relèvent du navigateur.
[Référence impression CSS](https://developer.mozilla.org/en-US/docs/Web/CSS/Guides/Media_queries/Printing)
et [print()](https://developer.mozilla.org/en-US/docs/Web/API/Window/print).

Cette V1 n’archive pas le rapport côté serveur et ne fusionne pas les diagnostics,
alertes ou interventions à des dates différentes. Les copies imprimées/PDF déjà
remises ne peuvent pas être révoquées, comme toute copie locale de données lues.
Le contrôle de permission concerne les nouvelles lectures ; une impression directe
par le menu du navigateur utilise le document déjà affiché.

## Vérification

Tests de calcul, zéro/absence, couverture, sources/versions, périodes bornées,
appels protégés et révocation finale dans `frontend/tests/supervision-report.test.ts`.
La recette de rendu utilise un navigateur local sur ordinateur et les mesures
publiques de la base, sans modifier les comptes ou données habituels.
Les résultats exécutés et limites sont consignés dans la progression et D79.
