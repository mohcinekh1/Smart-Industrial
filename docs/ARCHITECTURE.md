# Architecture de la livraison

Le navigateur charge une interface React compilée, servie par Nginx. Toutes les requêtes métier passent par `/api` sur la même origine. Nginx transmet ces appels à Spring Boot, qui contrôle la session, le jeton CSRF lors des écritures, les rôles et l’accès à l’installation.

Spring Boot utilise PostgreSQL/TimescaleDB pour le référentiel, les mesures, les analyses archivées et le workflow. Le backend appelle FastAPI avec une clé interne pour les inférences. La simulation s’exécute dans un processus Python limité, lancé par le backend ; ce worker ne reçoit aucun chemin de fichier du navigateur.

| Service Compose | Responsabilité | Exposition |
|---|---|---|
| `database` | PostgreSQL 17, TimescaleDB et volume persistant | Réseau Docker uniquement |
| `initialize` | Neuf migrations et jeu initial sur volume neuf | Processus ponctuel ; code de sortie attendu : 0 |
| `ai` | Inférence des modèles solaires sauvegardés | Réseau Docker, port interne 8001 |
| `backend` | API, authentification, permissions et orchestration | Réseau Docker, port interne 8080 |
| `frontend` | Nginx, interface et proxy API/SSE | `127.0.0.1:5174` par défaut |

La base initiale reconnue est réutilisée sans effacement ni réinitialisation des mots de passe. Une base préexistante non reconnue est refusée par le bootstrap. Les empreintes des fixtures et des poids des modèles sont vérifiées. Les secrets sont configurés dans `.env`, exclu de Git et des images.

## Structure du code

```text
Smart-Industrial/
├── frontend/src/
│   ├── app/                 navigation, session et installation active
│   ├── components/          composants partagés
│   ├── design-system/       styles et présentation
│   ├── features/            pages métier
│   └── services/            clients des API Spring
├── backend/src/main/java/com/siip/platform/
│   ├── security/            sessions, CSRF et authentification
│   ├── identity/            utilisateurs, rôles et affectations
│   ├── admin/               gestion des comptes
│   ├── catalog/             installations, équipements et capteurs
│   ├── measurements/        observations et qualité
│   ├── diagnostics/         inférence et historique
│   ├── workflow/            alertes et interventions
│   ├── simulation/          appels au worker physique
│   └── audit/               traçabilité
├── ai-service/
│   ├── app.py               application FastAPI
│   ├── laboratory.py        orchestration des trois modèles
│   ├── anomaly/             M1 : sous-performance PVDAQ
│   ├── classification/      M2 : normal / ombrage PV Réunion
│   └── forecast/            M3 : prévision PVDAQ
├── simulation-service/      moteurs, profils et références physiques
├── infrastructure/
│   ├── docker/              images, Nginx et entrée backend
│   ├── bootstrap/           installation et fixtures publiques
│   ├── database/migrations/ schéma SQL versionné
│   └── mosquitto/           outils MQTT de développement, optionnels
├── scripts/                 lancement et sauvegarde
├── docs/                    contrats, données et rapport fourni
└── compose.yaml             orchestration de la démonstration
```

La démonstration démarre avec un extrait historique PVDAQ ; MQTT n’est pas requis par le `compose.yaml` de livraison. Les outils d’acquisition et de rejeu existants sont conservés dans `infrastructure/mosquitto/`. Ils ne constituent pas un raccordement effectif à une centrale.

Les trois rôles sont `PLATFORM_ADMIN`, `MAINTENANCE_MANAGER` et `OPERATOR`. Les comptes de démonstration technicien et opérateur partagent le rôle `OPERATOR` ; leurs actions dépendent aussi des interventions attribuées. Les autorisations métier dépendent de l’affectation à une installation. Le responsable décide de l’alerte et de l’intervention ; un modèle ne confirme jamais automatiquement une panne. La validation finale conserve le compte rendu et journalise séparément la décision du responsable.

Les [contrats détaillés](contracts/) et les [dictionnaires SQL](data/) décrivent les opérations et champs. Les anciens bilans de phase sont archivés séparément et ne décrivent pas nécessairement cette livraison.
