# Qualification des entrées du Modèle 1 — phase 09C

Ce rapport contrôle le pilote PVDAQ 2107 au compteur AC. Il ne valide pas sa fiabilité industrielle.

| Période | Intervalles | Mesures admissibles | Fenêtres candidates avant référence |
|---|---:|---:|---:|
| train | 20443 | 8056 | 7280 |
| validation | 5856 | 2556 | 2353 |
| test | 3072 | 1103 | 1007 |

Les motifs de fenêtre sont exclusifs et leur somme égale le nombre d’intervalles.

| Motif | Nombre |
|---|---:|
| HISTORY_NOT_READY | 1075 |
| LOW_IRRADIANCE | 8102 |
| MISSING_MEASUREMENTS | 9554 |
| WINDOW_CANDIDATE | 10640 |

## Limites

- Candidatures de fenêtres avant calcul de la puissance attendue : aucun score produit.
- Une référence approuvée doit encore produire une puissance attendue finie et strictement positive.
- Le zéro de puissance est une observation valide ; le pilote le retire de son apprentissage.
- Les périodes de test ont déjà été évaluées dans le pilote v1 ; elles ne sont pas un test final vierge pour v2.
- Absence de labels indépendants de panne, biais de référence connu et transfert à un autre site non validé.
- Aucune source physique, nouvel entraînement ou inférence FastAPI ajouté par cette qualification.

## Preuves

Les bruts, le CSV préparé et les partitions sont vérifiés par empreinte et par reconstruction.
Le manifeste `summary.json` et les décisions `input_decisions.csv` identifient chaque intervalle.
Aucun artefact sérialisé n’a été chargé. Les résultats du pilote sont des références historiques, sans nouvel essai.
