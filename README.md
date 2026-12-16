# Smart Industrial Intelligence Platform

Plateforme de supervision photovoltaïque développée dans le cadre du PFA de **Mohcine Khafif — EMSI**. Elle réunit les mesures d’une installation, trois modèles de Machine Learning, le suivi des alertes et des interventions, ainsi qu’un espace de simulation solaire.

Cette livraison concerne **une entreprise, le domaine solaire et les ordinateurs**. Elle utilise des observations publiques historiques et des exemples de workflow identifiés comme démonstration. Aucun capteur physique n’est nécessaire pour l’essayer.

## Fonctionnalités

- **Authentification et accès** : sessions, rôles, affectations aux installations et gestion des comptes par l’administrateur.
- **Dashboard** : puissance AC, énergie estimée, irradiance, température, choix des dates et qualité des mesures.
- **Équipements** : compteur, station météo, capteurs, historique, suivi de la dernière mesure et représentation 3D illustrative.
- **Diagnostic IA** : sous-performance, classification normal/ombrage, prévision à 15 minutes ; sauvegarde et historique des analyses.
- **Alertes et maintenance** : examen humain d’un diagnostic, acquittement, affectation, compte rendu et validation de l’intervention.
- **Simulation** : comparaison de conditions météo et atelier de neuf panneaux avec ombrage et déconnexion pris en compte dans le calcul.
- **Rapport de supervision** : bilan de la période consultée, export des mesures et impression/PDF depuis le navigateur.

## Installation pour le jury

### Prérequis

- Git et Docker avec **Docker Compose v2**. Sous Windows : Docker Desktop démarré en mode conteneurs Linux.
- Une connexion Internet pour télécharger les images et dépendances lors de la première construction.
- Un ordinateur x86-64 ; prévoir environ 8 Go de mémoire disponible pour Docker et de l’espace pour les images. Livraison vérifiée avec Docker Desktop sur Windows.

**Python, Java, Node.js et PostgreSQL ne sont pas à installer séparément.** Le code, les poids des modèles et les données de consultation sont inclus dans le dépôt.

```bash
git clone https://github.com/mohcinekh1/Smart-Industrial.git
cd Smart-Industrial
```

**Windows :** double-cliquer sur **`Lancer_SIIP.cmd`**. Le lanceur crée la configuration locale si elle manque, construit les conteneurs et ouvre l’application après le contrôle de démarrage.

**Ou, depuis un terminal :** créer d’abord `.env` :

```powershell
# PowerShell
Copy-Item .env.example .env
```

```bash
# Linux / macOS
cp .env.example .env
```

Puis lancer :

```bash
docker compose up --build -d --wait --wait-timeout 300
```

La première construction télécharge les dépendances ; sa durée dépend de la connexion. Les relances réutilisent les images et la base.

Ouvrir **[http://127.0.0.1:5174/](http://127.0.0.1:5174/)**. L’application commence par la connexion.

### Comptes de démonstration

Sur une **nouvelle installation Docker**, ces quatre comptes utilisent le mot de passe **`SiipDemo2026!`**, configurable dans `.env` **avant la première initialisation**.

| Rôle | Adresse e-mail | Parcours principal |
|---|---|---|
| Administrateur | `admin-qa@example.invalid` | Créer, modifier, désactiver et attribuer les comptes et rôles. |
| Responsable de maintenance | `workflow-manager-qa@example.invalid` | Consulter les diagnostics, examiner les alertes, planifier et valider les interventions. |
| Technicien | `workflow-tech-qa@example.invalid` | Consulter son installation et renseigner les interventions attribuées. |
| Opérateur | `operator@example.invalid` | Consulter les mesures et les informations accessibles selon ses droits. |

L’administrateur n’a pas automatiquement accès aux données métier. Il n’existe pas d’inscription publique. Les mots de passe d’une ancienne installation locale restent propres à cette installation ; ils ne sont pas remplacés par ces comptes Docker.

### Parcours conseillé

1. Se connecter comme responsable et ouvrir l’installation **PVDAQ 2107**.
2. Consulter le Dashboard et changer la date, puis explorer les équipements et leurs mesures.
3. Ouvrir **Diagnostic IA**, lancer chaque modèle et consulter l’historique sauvegardé. M2 présente son expérience PV Réunion séparément.
4. Consulter une alerte et l’intervention associée. Les exemples inclus montrent plusieurs états du workflow ; les actions dépendent du rôle et de l’affectation.
5. Essayer les deux modes de **Simulation**, accepter leurs hypothèses puis modifier les paramètres et comparer la production.
6. Se déconnecter et essayer les comptes technicien, opérateur et administrateur.

## Architecture

```mermaid
flowchart LR
    U["Navigateur ordinateur"] --> N["Nginx · React / TypeScript"]
    N -->|"/api · session + CSRF"| B["Java 21 · Spring Boot"]
    B --> DB[("PostgreSQL 17 / TimescaleDB")]
    B -->|"Clé interne"| A["Python · FastAPI · modèles ML"]
    B --> S["Worker Python · pvlib / SciPy"]
    I["Initialisation : migrations + données publiques"] --> DB
```

Seul le port web `5174` est publié sur `127.0.0.1`. La base et le service IA communiquent sur le réseau interne Docker. Les données sont conservées dans un volume Docker.

| Dossier | Contenu |
|---|---|
| [`frontend/`](frontend/) | Interface React/TypeScript, graphiques et scène Three.js / React Three Fiber. |
| [`backend/`](backend/) | API Spring Boot, sécurité, accès aux données et workflows métier. |
| [`ai-service/`](ai-service/) | FastAPI, modèles sauvegardés, protocoles, préparation et évaluations. |
| [`simulation-service/`](simulation-service/) | Calculs physiques, profils, hypothèses et provenance des paramètres. |
| [`infrastructure/`](infrastructure/) | Images Docker, migrations, données initiales et outils d’acquisition. |
| [`scripts/`](scripts/) | Lanceurs et outils de développement. |
| [`docs/`](docs/) | Architecture, contrats d’API, dictionnaires et rapport fourni. |

Voir l’[architecture détaillée](docs/ARCHITECTURE.md) et les [données, modèles et limites](docs/DONNEES_ET_MODELES.md).

## Données et modèles IA

| Modèle | Approche livrée | Source et portée |
|---|---|---|
| M1 — Sous-performance | Estimation de puissance attendue puis Isolation Forest sur les écarts | Compteur AC de PVDAQ 2107 ; signalement à examiner, sans diagnostic automatique de panne. |
| M2 — Normal / ombrage | Arbre de décision, comparé à une règle simple et à XGBoost | Expériences annotées de PV Réunion ; aucune application directe au site PVDAQ. |
| M3 — Prévision à 15 minutes | HistGradientBoostingRegressor, comparé à la persistance et à une rampe linéaire | PVDAQ 2107 ; test chronologique sur le même site. Ce modèle ne calcule pas une durée de vie restante. |

Les fichiers nécessaires à l’inférence sont inclus ; aucun entraînement ne se déclenche à l’ouverture d’une page. Les gros téléchargements de recherche et les travaux éoliens annulés ne font pas partie de cette livraison.

Les mesures sont **historiques**. Un flux SSE ou un rejeu renouvelle l’affichage sans transformer ces observations en mesures physiques en direct. Les alertes et interventions initiales sont des scénarios de démonstration, pas des incidents industriels certifiés. Les modèles et simulations restent expérimentaux ; leur validité industrielle et leur transfert à une autre installation ne sont pas établis.

Sources : [PVDAQ / OEDI](https://data.openei.org/submissions/4568), DOI `10.25984/1846021`, et [PV Réunion](https://zenodo.org/records/7828879), DOI `10.5281/zenodo.7828879`, sous [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Les références CEC de simulation conservent leur provenance dans `simulation-service/references/`.

## Exploitation locale

```bash
docker compose ps -a                 # initialize doit terminer avec le code 0
docker compose logs --tail=80        # Journaux
docker compose stop                 # Arrêter en conservant les données
docker compose up -d --wait          # Relancer
docker compose down                 # Retirer les conteneurs, conserver le volume
```

**Ne pas ajouter `-v` à `docker compose down` si les données doivent être conservées.** Un changement de mot de passe dans `.env` ne modifie pas les comptes d’un volume déjà initialisé ; utiliser l’administration de l’application pour les comptes utilisateurs. Garder aussi le mot de passe PostgreSQL initial pour ce volume.

### Sauvegarde

Sous Windows, depuis la racine :

```powershell
powershell -ExecutionPolicy Bypass -File scripts/backup-docker.ps1
```

Le fichier PostgreSQL est copié dans `.local/backups/`, hors Git. Pour les autres systèmes :

```bash
docker compose exec -T database pg_dump -U siip_owner -d siip -Fc -f /tmp/siip.dump
docker compose cp database:/tmp/siip.dump ./siip.dump
```

Une sauvegarde se restaure dans une base distincte avec `pg_restore` ; ne pas écraser une base de travail sans l’avoir sauvegardée. Les outils de développement correspondants sont dans `infrastructure/database/`.

### En cas de difficulté

- **Docker indisponible** : démarrer Docker Desktop et attendre que son moteur soit prêt.
- **Port 5174 occupé** : arrêter l’ancienne instance ou définir `SIIP_HTTP_PORT=5175` dans `.env`, relancer Compose et ouvrir cette nouvelle adresse.
- **Service en erreur** : utiliser `docker compose ps -a` puis `docker compose logs initialize backend ai --tail=80`. Ne pas supprimer le volume pour résoudre une erreur de connexion.
- **Erreur pendant un téléchargement** : vérifier la connexion et relancer `docker compose up --build -d --wait --wait-timeout 300`.

Le déploiement fourni sert à une démonstration locale. L’exposition Internet exige notamment HTTPS, des secrets renouvelés, une configuration des cookies adaptée et une gestion SQL des privilèges distincte du propriétaire de la base.

## Vérification et rapport

La livraison Docker est vérifiée sur une base neuve : initialisation, connexions par rôle, trois inférences avec historique, consultations du workflow et deux simulations. Les tests logiciels ne remplacent pas une validation scientifique ou un essai sur des équipements réels.

Le [rapport PFA fourni par l’auteur](docs/rapport/Rapport_PFA.docx) est conservé **sans modification**. Les anciens rapports, ZIP, captures de travail et études annulées sont archivés hors du dépôt.
