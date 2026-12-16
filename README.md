# Smart Industrial Intelligence Platform

## Installation

### Prérequis

- Git.
- Docker avec Docker Compose v2. Sous Windows, démarrer Docker Desktop en mode conteneurs Linux.
- Un ordinateur x86-64 avec environ 8 Go de mémoire disponible pour Docker.
- Une connexion Internet pour la première construction.

Python, Java, Node.js et PostgreSQL sont installés dans les conteneurs Docker.

### 1. Récupérer le projet

```bash
git clone https://github.com/mohcinekh1/Smart-Industrial.git
cd Smart-Industrial
```

### 2. Créer la configuration

Sous Windows avec PowerShell :

```powershell
Copy-Item .env.example .env
```

Sous Linux ou macOS :

```bash
cp .env.example .env
```

Le fichier `.env` définit le port de l’application, le mot de passe PostgreSQL, la clé interne du service IA et le mot de passe initial des comptes. Adapter ces valeurs si nécessaire avant le premier démarrage. Conserver ce fichier localement, hors Git.

### 3. Démarrer l’application

Depuis la racine du projet :

```bash
docker compose up --build -d --wait --wait-timeout 300
```

Le premier lancement télécharge les dépendances, construit les images et initialise la base de données. Les données et les modèles nécessaires sont inclus dans le dépôt.

Ouvrir **[http://127.0.0.1:5174/](http://127.0.0.1:5174/)**.

**Alternative sous Windows :** après avoir récupéré le projet, double-cliquer sur `Lancer_SIIP.cmd`. Le lanceur crée `.env` s’il est absent, démarre les services et ouvre l’application.

### 4. Première connexion

Les comptes suivants sont créés lors de l’initialisation d’une nouvelle base Docker :

| Compte | Adresse e-mail |
|---|---|
| Administrateur | `admin-qa@example.invalid` |
| Responsable de maintenance | `workflow-manager-qa@example.invalid` |
| Technicien | `workflow-tech-qa@example.invalid` |
| Opérateur | `operator@example.invalid` |

Mot de passe initial : **`SiipDemo2026!`**, ou la valeur définie dans `SIIP_DEMO_PASSWORD` avant l’initialisation.

Les relances conservent les comptes et les données. Modifier `.env` après l’initialisation ne change pas les mots de passe déjà enregistrés ; les comptes utilisateurs se gèrent ensuite dans l’application.

### Arrêter et relancer

```bash
# Arrêter les services sans supprimer les données
docker compose stop

# Relancer les services
docker compose up -d --wait
```

Les données sont conservées dans un volume Docker. Ne pas utiliser `docker compose down -v` pour un simple arrêt.

### Vérifier le démarrage

```bash
# État des services
docker compose ps -a

# Journaux de démarrage
docker compose logs initialize backend ai --tail=80
```

Le service `initialize` doit terminer avec le code `0`. Les autres services doivent être démarrés et signalés `healthy`.

Si le port `5174` est occupé, définir `SIIP_HTTP_PORT=5175` dans `.env`, relancer `docker compose up -d --wait`, puis ouvrir [http://127.0.0.1:5175/](http://127.0.0.1:5175/).
