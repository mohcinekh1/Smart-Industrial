output "application_url" {
  description = "Adresse de l'environnement Terraform local."
  value       = "http://127.0.0.1:${var.http_port}/"
}

output "containers" {
  description = "Conteneurs geres par Terraform, distincts des conteneurs Compose."
  value = {
    database   = docker_container.database.name
    initialize = docker_container.initialize.name
    ai         = docker_container.ai.name
    backend    = docker_container.backend.name
    frontend   = docker_container.frontend.name
  }
}

output "database_volume" {
  description = "Volume persistant protege contre une destruction Terraform accidentelle."
  value       = docker_volume.database.name
}

output "network" {
  description = "Reseau Docker propre a cet environnement."
  value       = docker_network.application.name
}

output "initialize_exit_code" {
  description = "Code de sortie attendu de l'initialisation : 0."
  value       = docker_container.initialize.exit_code
}
