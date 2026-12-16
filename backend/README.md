# Backend Spring Boot

Le backend applique l’authentification par session, la protection CSRF, les permissions par rôle et par installation, puis expose les API de supervision, diagnostic IA, alertes, maintenance, simulation et administration.

Le démarrage de référence utilise le [Compose racine](../compose.yaml). Son image compile le projet pour Java 21 et lance `target/siip-backend.jar` avec le profil HTTP `security-local`. Les tables sont installées par le service `initialize` ; Hibernate valide le schéma sans le recréer.

## Modules

- `security/`, `identity/`, `admin/` : connexion, comptes, rôles, sessions et affectations.
- `catalog/`, `measurements/`, `api/` : installations, équipements, capteurs, observations et qualité.
- `diagnostics/` : clients internes FastAPI, validation des réponses et historique des trois tâches.
- `workflow/`, `audit/` : alertes, interventions, transitions et traçabilité transactionnelle.
- `simulation/` : contrôle des paramètres et exécution du worker Python.

Les clients IA n’acceptent que localhost ou le service Docker `ai`, avec une clé interne. Les informations d’accès, chemins Python et empreintes des profils sont injectés par la configuration et l’entrée Docker, jamais par le navigateur.

Les contrats publics sont dans `openapi-*.json` et [docs/contracts/](../docs/contracts/). Les tests unitaires et d’intégration sont dans `src/test/java/`. Les tests SQL et HTTP d’intégration nécessitent une base de recette explicitement configurée ; ne pas les lancer contre une base de travail.

Voir le [README principal](../README.md) pour installer et essayer la plateforme avec les comptes de démonstration.
