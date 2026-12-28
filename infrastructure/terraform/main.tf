locals {
  # Compose fournit les definitions ; Terraform gere ses propres ressources Docker.
  delivery = yamldecode(file("${path.module}/../../compose.yaml"))
  application_images = {
    for service in ["frontend", "backend", "ai", "initialize"] :
    service => "${local.delivery.name}-${service}:latest"
  }
  labels = {
    "siip.managed-by" = "terraform"
    "siip.stack"      = var.stack_name
  }
  # Les images construites par Compose transmettent leurs labels aux conteneurs.
  # Masquer le projet herite empeche Compose de gerer ces conteneurs Terraform.
  container_labels = merge(local.labels, { "com.docker.compose.project" = "" })
}

# Images preparees avec Docker Compose, consultees sans en prendre la gestion.
data "docker_image" "application" {
  for_each = local.application_images
  name     = each.value
}

data "docker_image" "database" {
  name = local.delivery.services.database.image
}

resource "random_password" "service" {
  for_each = toset(["database", "ai"])
  length   = 48
  special  = false
}

resource "docker_network" "application" {
  name   = "${var.stack_name}-network"
  driver = "bridge"

  dynamic "labels" {
    for_each = local.labels
    content {
      label = labels.key
      value = labels.value
    }
  }
}

resource "docker_volume" "database" {
  name = "${var.stack_name}-database"

  dynamic "labels" {
    for_each = local.labels
    content {
      label = labels.key
      value = labels.value
    }
  }

  lifecycle {
    prevent_destroy = true
  }
}

resource "docker_container" "database" {
  name         = "${var.stack_name}-database"
  image        = data.docker_image.database.id
  restart      = "unless-stopped"
  command      = local.delivery.services.database.command
  wait         = true
  wait_timeout = var.startup_timeout_seconds
  env = [for name, value in merge(local.delivery.services.database.environment, {
    POSTGRES_PASSWORD = random_password.service["database"].result
  }) : "${name}=${value}"]

  networks_advanced {
    name    = docker_network.application.name
    aliases = ["database"]
  }
  volumes {
    volume_name    = docker_volume.database.name
    container_path = "/var/lib/postgresql/data"
  }
  healthcheck {
    # Le serveur temporaire d'initdb n'ecoute pas en TCP : attendre le serveur final.
    test = ["CMD", "pg_isready", "-h", "127.0.0.1",
      "-U", local.delivery.services.database.environment.POSTGRES_USER,
    "-d", local.delivery.services.database.environment.POSTGRES_DB]
    interval = local.delivery.services.database.healthcheck.interval
    timeout  = local.delivery.services.database.healthcheck.timeout
    retries  = local.delivery.services.database.healthcheck.retries
  }
  dynamic "labels" {
    for_each = local.container_labels
    content {
      label = labels.key
      value = labels.value
    }
  }
}

resource "docker_container" "initialize" {
  name     = "${var.stack_name}-initialize"
  image    = data.docker_image.application["initialize"].id
  restart  = "no"
  must_run = false
  attach   = true
  logs     = true
  env = [for name, value in merge(local.delivery.services.initialize.environment, {
    PGPASSWORD         = random_password.service["database"].result
    SIIP_DEMO_PASSWORD = var.demo_password
  }) : "${name}=${value}"]

  networks_advanced {
    name = docker_network.application.name
  }
  dynamic "labels" {
    for_each = local.container_labels
    content {
      label = labels.key
      value = labels.value
    }
  }
  timeouts {
    create = "${var.startup_timeout_seconds}s"
  }
  lifecycle {
    postcondition {
      condition     = self.exit_code == 0
      error_message = "L'initialisation a echoue. Consulter les journaux du conteneur initialize avant de poursuivre."
    }
  }
  depends_on = [docker_container.database]
}

resource "docker_container" "ai" {
  name         = "${var.stack_name}-ai"
  image        = data.docker_image.application["ai"].id
  restart      = "unless-stopped"
  wait         = true
  wait_timeout = var.startup_timeout_seconds
  env = [for name, value in merge(local.delivery.services.ai.environment, {
    SIIP_AI_API_KEY = random_password.service["ai"].result
  }) : "${name}=${value}"]

  networks_advanced {
    name    = docker_network.application.name
    aliases = ["ai"]
  }
  healthcheck {
    test         = local.delivery.services.ai.healthcheck.test
    interval     = local.delivery.services.ai.healthcheck.interval
    timeout      = local.delivery.services.ai.healthcheck.timeout
    retries      = local.delivery.services.ai.healthcheck.retries
    start_period = local.delivery.services.ai.healthcheck.start_period
  }
  dynamic "labels" {
    for_each = local.container_labels
    content {
      label = labels.key
      value = labels.value
    }
  }
}

resource "docker_container" "backend" {
  name         = "${var.stack_name}-backend"
  image        = data.docker_image.application["backend"].id
  restart      = "unless-stopped"
  wait         = true
  wait_timeout = var.startup_timeout_seconds
  env = [for name, value in merge(local.delivery.services.backend.environment, {
    SIIP_DB_PASSWORD                   = random_password.service["database"].result
    SIIP_AI_API_KEY                    = random_password.service["ai"].result
    SERVER_SERVLET_SESSION_COOKIE_NAME = "${upper(replace(var.stack_name, "-", "_"))}_SESSION"
  }) : "${name}=${value}"]

  networks_advanced {
    name    = docker_network.application.name
    aliases = ["backend"]
  }
  healthcheck {
    test         = local.delivery.services.backend.healthcheck.test
    interval     = local.delivery.services.backend.healthcheck.interval
    timeout      = local.delivery.services.backend.healthcheck.timeout
    retries      = local.delivery.services.backend.healthcheck.retries
    start_period = local.delivery.services.backend.healthcheck.start_period
  }
  dynamic "labels" {
    for_each = local.container_labels
    content {
      label = labels.key
      value = labels.value
    }
  }
  depends_on = [docker_container.initialize, docker_container.ai]
}

resource "docker_container" "frontend" {
  name         = "${var.stack_name}-frontend"
  image        = data.docker_image.application["frontend"].id
  restart      = "unless-stopped"
  wait         = true
  wait_timeout = var.startup_timeout_seconds

  networks_advanced {
    name    = docker_network.application.name
    aliases = ["frontend"]
  }
  ports {
    internal = 80
    external = var.http_port
    ip       = "127.0.0.1"
  }
  healthcheck {
    test     = local.delivery.services.frontend.healthcheck.test
    interval = local.delivery.services.frontend.healthcheck.interval
    timeout  = local.delivery.services.frontend.healthcheck.timeout
    retries  = local.delivery.services.frontend.healthcheck.retries
  }
  dynamic "labels" {
    for_each = local.container_labels
    content {
      label = labels.key
      value = labels.value
    }
  }
  depends_on = [docker_container.backend]
}
