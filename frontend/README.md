# Interface React / TypeScript

Interface de supervision pour ordinateur : authentification, Dashboard, équipements et visualisation 3D, Diagnostic IA, alertes, maintenance, simulation et administration. Les accès sont contrôlés côté serveur ; masquer une action dans l’interface ne remplace pas le contrôle des permissions.

Le [Compose racine](../compose.yaml) construit le frontend puis sert les fichiers statiques avec Nginx. `/api` est transmis au backend sur la même origine, y compris le suivi SSE.

## Organisation

- `src/app/` : session, installation active, navigation et disposition.
- `src/features/` : pages et composants métier.
- `src/services/` : appels HTTP et contrats TypeScript.
- `src/components/`, `src/design-system/` : composants et styles partagés.
- `public/` : illustrations et ressources statiques.
- `tests/` : contrôles des clients et transformations de données.

Pour le développement hors Docker, utiliser la version Node définie dans `package.json`, exécuter `npm ci` puis `npm run build`. Le proxy Vite local vise le backend 8082 par défaut, configurable par `SIIP_BACKEND_PORT`. L’entrée historique 5173 redirige les navigations vers l’application compilée 5174 sur le poste de développement.

Voir le [README principal](../README.md) pour le lancement et les comptes de première connexion. Les observations historiques, les résultats expérimentaux et les géométries illustratives restent explicitement identifiés.
