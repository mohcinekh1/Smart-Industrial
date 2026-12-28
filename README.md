# Smart Industrial Intelligence Platform

**Smart Industrial Intelligence Platform (SIIP)** est une application de supervision photovoltaïque qui centralise les mesures d’une installation solaire, analyse son fonctionnement avec trois modèles de Machine Learning et accompagne le suivi des alertes et des interventions de maintenance.

La version actuelle est destinée à une utilisation sur ordinateur. Elle utilise des observations publiques historiques et des scénarios de démonstration pour permettre un fonctionnement local avec Docker.

Le périmètre applicatif est exclusivement photovoltaïque : les catalogues consultables et les accès aux installations sont limités au domaine solaire. Les migrations appliquées et les données des bases existantes sont conservées lors des mises à jour.

## Fonctionnalités

- **Dashboard solaire** : consultation de la puissance AC, de l’énergie estimée, de l’irradiance et de la température, avec sélection des dates et contrôle de la disponibilité des mesures.
- **Équipements et monitoring** : référentiel des équipements et capteurs, historique des observations et suivi de la dernière mesure disponible.
- **Diagnostic IA** : exécution des trois modèles, présentation de leurs résultats, sauvegarde des analyses et consultation de leur historique.
- **Alertes et maintenance** : création d’une alerte à partir d’un diagnostic signalé, examen, affectation d’une intervention, compte rendu et validation par le responsable.
- **Simulation solaire** : comparaison de conditions météorologiques et atelier de neuf panneaux avec calcul des effets de l’ombrage et de la déconnexion d’un panneau.
- **Visualisation 3D** : représentation illustrative des équipements et association des mesures disponibles au compteur et à la station météo.
- **Gestion des accès** : authentification, comptes, rôles et affectations aux installations. Les actions accessibles dépendent des autorisations de l’utilisateur.

## Modèles d’intelligence artificielle

Les trois modèles répondent à des questions différentes : **la production présente-t-elle un écart inhabituel ?**, **les mesures correspondent-elles à un fonctionnement normal ou à un ombrage ?**, et **quelle puissance sera produite au prochain quart d’heure ?**

| Modèle | Objectif | Algorithme utilisé | Source des données |
|---|---|---|---|
| **M1 — Détection de sous-performance** | Repérer des écarts inhabituels entre la puissance mesurée et une référence attendue. | Régression de référence par gradient boosting, puis **Isolation Forest** sur les écarts. | **PVDAQ 2107**, mesures au compteur AC du site. |
| **M2 — Classification normal / ombrage** | Proposer une classe à partir des mesures électriques et météorologiques. | **Arbre de décision**, sélectionné après comparaison avec une règle simple et XGBoost. | **PV Réunion**, expériences annotées sur un onduleur distinct de PVDAQ. |
| **M3 — Prévision de production** | Estimer la puissance AC moyenne du prochain intervalle de **15 minutes**. | **HistGradientBoostingRegressor**, comparé à la persistance, à une tendance linéaire et à Ridge. | **PVDAQ 2107**, historique du compteur AC. |

### M1 — Détecter une sous-performance

Le modèle utilise la puissance AC en kW, l’irradiance dans le plan des panneaux en W/m² et la température ambiante en °C, sur une grille de 15 minutes. Il estime d’abord une puissance de référence selon la météo et le calendrier, puis examine les écarts sur quatre intervalles consécutifs avec Isolation Forest.

Le résultat présente la puissance observée, la puissance attendue, les écarts, le score d’anomalie et la comparaison avec une règle simple. Un signalement correspond à une **sous-performance à examiner** ; sa cause doit être vérifiée par une personne.

### M2 — Distinguer un fonctionnement normal d’un ombrage

Le modèle analyse des fenêtres d’une minute contenant notamment la puissance, les tensions et courants AC/DC, l’irradiance et la température ambiante. Il retourne **normal**, **ombrage** ou **indéterminé** lorsque les données ne permettent pas de conclure.

Cette classification est présentée comme une expérience PV Réunion séparée. Son utilisation sur le site PVDAQ nécessiterait des données adaptées et une validation du transfert. Le candidat conservé n’atteint pas le gain minimal prévu par son protocole face à la règle simple.

### M3 — Prévoir le prochain quart d’heure

Le modèle exploite quatre intervalles de mesures déjà terminés, leurs variations et des variables temporelles pour prévoir la puissance AC du prochain intervalle. Les entrées utilisent uniquement des observations disponibles au moment de l’émission de la prévision.

Le résultat affiche la puissance prévue, une prévision de référence par persistance et une bande empirique issue des erreurs de validation. Cette bande décrit l’expérience historique et sa couverture future n’est pas garantie.

### Exécution et conditions d’utilisation

Les modèles sauvegardés sont inclus dans `ai-service/`. Le backend appelle FastAPI pour effectuer les inférences ; les consultations ne déclenchent aucun entraînement. Les versions, les empreintes des fichiers et la qualité des entrées sont contrôlées avant l’utilisation des résultats. Une analyse peut être refusée lorsque les mesures sont manquantes, incohérentes ou hors du domaine étudié.

Les protocoles utilisent des partitions temporelles et des baselines pour comparer les méthodes. Les résultats restent expérimentaux : les observations historiques, les exemples de maintenance et les simulations pédagogiques ne constituent pas une validation sur une centrale en exploitation. Un rejeu de données ou un rafraîchissement de l’interface ne représente pas une acquisition physique en direct.

Sources publiques : [PVDAQ / OEDI](https://data.openei.org/submissions/4568), DOI `10.25984/1846021`, et [PV Réunion](https://zenodo.org/records/7828879), DOI `10.5281/zenodo.7828879`, sous licence [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Les manifestes de données et les fichiers associés aux modèles conservent leur provenance.

## Technologies et organisation

| Composant | Technologies | Dossier |
|---|---|---|
| Interface web | React, TypeScript, graphiques, Three.js et React Three Fiber | [`frontend/`](frontend/) |
| API et logique métier | Java 21, Spring Boot, sessions et contrôle des accès | [`backend/`](backend/) |
| Service IA | Python, FastAPI, Scikit-learn et XGBoost | [`ai-service/`](ai-service/) |
| Simulation physique | Python, pvlib et SciPy | [`simulation-service/`](simulation-service/) |
| Déploiement et données | Docker Compose, Nginx, PostgreSQL, TimescaleDB et migrations SQL | [`infrastructure/`](infrastructure/) |

Le navigateur communique avec le backend sur `/api`. Spring Boot accède à la base, sollicite le service IA et lance le worker de simulation selon la fonctionnalité demandée. Docker Compose organise le démarrage des services et conserve les données dans un volume persistant.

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

## CI/CD avec GitHub Actions

Les workflows sont définis dans [`.github/workflows/ci.yml`](.github/workflows/ci.yml) et [`.github/workflows/cd.yml`](.github/workflows/cd.yml).

### CI — Vérification des modifications

La CI démarre pour chaque Pull Request vers `main`, chaque push sur `main` et les lancements manuels depuis l’onglet **Actions**. Un nouveau commit dans une Pull Request relance les vérifications.

| Contrôle | Vérifications exécutées |
|---|---|
| Frontend | Installation avec `npm ci`, compilation TypeScript/React et trois tests de session/CSRF. |
| Backend | Compilation Java 21, trois tests `CatalogSolarScopeTest` et création du JAR. |
| Docker et IA | Validation Compose avec `.env.example`, construction de l’image IA et une inférence par modèle sauvegardé sur les exemples historiques fournis. |
| Terraform | Vérification du format, installation des fournisseurs verrouillés et validation des fichiers, sans créer d’infrastructure. |

La CI ne lance pas les suites complètes, ne réentraîne aucun modèle et n’utilise pas la base ni le fichier `.env` du poste de développement. Les tests vérifient le fonctionnement logiciel ; ils ne constituent pas une qualification industrielle des modèles.

Pour essayer la CI, publier une branche contenant les workflows, puis ouvrir une Pull Request vers `main`. Les quatre contrôles apparaissent dans la Pull Request, avec leurs détails dans **Checks** et **Actions**. Un contrôle rouge indique une étape en échec ; un contrôle vert indique une étape réussie. Le blocage de la fusion en cas d’échec nécessite une règle de protection de `main` exigeant ces contrôles.

### CD — Publication des images

Après une CI réussie pour un push sur `main`, la CD récupère exactement le commit vérifié et publie quatre images dans GitHub Container Registry. Elle ne publie aucune image depuis une Pull Request.

Pour ce dépôt, les noms sont :

```text
ghcr.io/mohcinekh1/smart-industrial-frontend:sha-<commit-complet>
ghcr.io/mohcinekh1/smart-industrial-backend:sha-<commit-complet>
ghcr.io/mohcinekh1/smart-industrial-ai:sha-<commit-complet>
ghcr.io/mohcinekh1/smart-industrial-initialize:sha-<commit-complet>
```

La connexion à GHCR utilise le jeton automatique `GITHUB_TOKEN` avec la permission `packages: write`. Aucun identifiant Docker Hub n’est nécessaire. Les journaux et les empreintes des images apparaissent dans le workflow **CD** ; les paquets sont consultables dans **Packages**. Leur visibilité et les droits de lecture se règlent dans les paramètres de chaque paquet.

Le workflow CD doit être présent sur la branche par défaut pour être déclenché par la fin de la CI. Après la fusion initiale des workflows dans `main`, la CI du commit fusionné déclenche la première publication si tous ses contrôles réussissent.

Cette étape assure la livraison des images. L’environnement Terraform local décrit ci-dessous se démarre depuis le poste et utilise les images locales. Le démarrage par `compose.yaml` conserve son fonctionnement actuel et construit les images depuis les sources.

## Environnement local avec Terraform

Le dossier [`infrastructure/terraform/`](infrastructure/terraform/) décrit un second environnement Docker géré directement par Terraform. Il utilise les mêmes images applicatives, avec son propre réseau, ses cinq conteneurs et un volume PostgreSQL indépendant. Il est accessible sur **http://127.0.0.1:5180/** ; l’environnement Compose reste sur son port habituel.

Terraform consulte `compose.yaml` pour les paramètres des services et les contrôles de disponibilité. Il ne lance pas Docker Compose pour gérer les conteneurs. Les images sont préparées avec les Dockerfiles existants, puis Terraform utilise leurs identifiants locaux. Les deux outils ne gèrent pas les mêmes conteneurs, réseaux ou volumes.

Prérequis supplémentaires : Terraform **1.17.x**, Docker démarré en mode conteneurs Linux et le port `5180` disponible.

### Fichiers Terraform

| Fichier | Rôle |
|---|---|
| `versions.tf` | Versions des fournisseurs et emplacement de l’état local. |
| `providers.tf` | Connexion au contexte Docker local. |
| `main.tf` | Réseau, volume, secrets internes et cinq conteneurs. |
| `variables.tf` | Nom de l’environnement, port, contexte et paramètres initiaux. |
| `outputs.tf` | URL et noms des ressources créées. |
| `terraform.tfvars.example` | Exemple facultatif pour personnaliser les paramètres. |
| `.terraform.lock.hcl` | Versions et empreintes des fournisseurs vérifiées à l’initialisation. |

### Préparer les images

Depuis la racine du projet :

```bash
docker compose --env-file .env.example pull database
docker compose --env-file .env.example build
```

Ces commandes préparent les images sans démarrer les services Compose. L’exemple public suffit pour cette préparation ; Terraform génère ses propres mots de passe internes PostgreSQL et IA.

### Initialiser, vérifier et démarrer

```bash
terraform -chdir=infrastructure/terraform init
terraform -chdir=infrastructure/terraform fmt -check
terraform -chdir=infrastructure/terraform validate
terraform -chdir=infrastructure/terraform plan
terraform -chdir=infrastructure/terraform apply
```

Examiner le plan puis confirmer `apply`. Les services permanents attendent un état `healthy` ; le conteneur `initialize` doit terminer avec le code `0` avant le démarrage du backend.

Afficher l’adresse et les noms des conteneurs :

```bash
terraform -chdir=infrastructure/terraform output
```

La nouvelle base reçoit les quatre comptes de démonstration présentés dans ce README. Leur mot de passe initial est `SiipDemo2026!`, personnalisable par `demo_password` avant la première initialisation. Modifier cette variable ensuite ne réinitialise pas les mots de passe enregistrés. Le cookie de session possède un nom spécifique pour permettre l’utilisation simultanée des deux environnements.

### Configuration et conservation des données

Les valeurs par défaut suffisent sous Windows avec le contexte Docker Desktop `desktop-linux`. Sous Linux/macOS, le contexte `default` est sélectionné. Pour un autre contexte, adapter `docker_context` dans un fichier local `terraform.tfvars` à partir de l’exemple et consulter `docker context ls`.

L’état Terraform est conservé dans `infrastructure/terraform/.local/`. Il contient les informations de gestion et les secrets internes ; conserver ce dossier sur le poste. `.terraform/`, les états, plans et fichiers de valeurs privées sont exclus de Git et du contexte des images. Le fichier `.terraform.lock.hcl` reste versionné.

Le volume de la base possède `prevent_destroy = true` : une commande `terraform destroy` est refusée tant que cette protection est présente. Pour un simple arrêt de l’environnement par défaut :

```bash
docker stop siip-terraform-frontend siip-terraform-backend siip-terraform-ai siip-terraform-database
```

Une nouvelle commande `terraform apply` redémarre les services sans réinitialiser la base. Si le nom de l’environnement est personnalisé, utiliser les noms affichés par `terraform output containers`.

La CI vérifie uniquement le format, l’initialisation des fournisseurs et la validité des fichiers Terraform. Elle n’exécute pas `apply` et ne gère pas l’état du poste local.
