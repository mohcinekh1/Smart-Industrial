# PostgreSQL / TimescaleDB

Le lancement recommandé pour le jury utilise le [Compose racine](../../compose.yaml) : base interne `siip`, volume persistant, migrations et jeu de démonstration installés automatiquement par `initialize`.

Les neuf fichiers `migrations/V001__*.sql` à `V009__*.sql` définissent les 22 tables métier, les contraintes, les catalogues, l’admission des mesures, les identifiants hachés, l’historique IA, les alertes, les interventions et l’administration des comptes. Les [dictionnaires](../../docs/data/) décrivent le schéma. Le bootstrap Docker se trouve dans `../bootstrap/` et vérifie les empreintes des données initiales.

## Outillage de développement

Le `compose.yaml` de **ce sous-dossier** correspond à l’environnement SQL historique : port local 5432 et volume distinct. Il ne remplace pas le Compose racine et n’est pas requis pour essayer l’application.

- `db.py` : connexion, migrations et utilitaires SQL.
- `validate.py` : intégration sur une base de recette dédiée.
- `backup.py` : sauvegarde et restauration vers une nouvelle base de développement.
- `import_pvdaq_sample.py`, `import_pvdaq_diagnostics.py` : chargement des observations publiques selon leurs contrats.
- `.local/` : données privées du poste, exclues de Git.

Pour sauvegarder la livraison Docker, utiliser `../../scripts/backup-docker.ps1` ou les commandes du [README principal](../../README.md). Ne pas supprimer un volume pour corriger un problème d’identifiants et ne pas restaurer sur une base de travail sans sauvegarde préalable.
