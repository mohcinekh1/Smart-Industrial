variable "stack_name" {
  description = "Prefixe des ressources de cet environnement Terraform independant."
  type        = string
  default     = "siip-terraform"

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{2,30}$", var.stack_name))
    error_message = "Utiliser 3 a 31 caracteres : lettres minuscules, chiffres et tirets."
  }
}

variable "http_port" {
  description = "Port local de l'interface, distinct du port 5174 de Docker Compose."
  type        = number
  default     = 5180

  validation {
    condition     = var.http_port >= 1024 && var.http_port <= 65535 && floor(var.http_port) == var.http_port
    error_message = "Le port doit etre un entier compris entre 1024 et 65535."
  }
}

variable "docker_context" {
  description = "Contexte Docker CLI ; null choisit desktop-linux sous Windows et default sous Linux/macOS."
  type        = string
  default     = null
}

variable "demo_password" {
  description = "Mot de passe initial des quatre comptes de la nouvelle base de demonstration."
  type        = string
  sensitive   = true
  default     = "SiipDemo2026!"

  validation {
    condition     = length(var.demo_password) >= 12 && length(base64encode(var.demo_password)) <= 96
    error_message = "Le mot de passe doit contenir au moins 12 caracteres et au plus 72 octets UTF-8."
  }
}

variable "startup_timeout_seconds" {
  description = "Delai maximal pour attendre la disponibilite de chaque service."
  type        = number
  default     = 300

  validation {
    condition     = var.startup_timeout_seconds >= 60 && var.startup_timeout_seconds <= 900 && floor(var.startup_timeout_seconds) == var.startup_timeout_seconds
    error_message = "Le delai doit etre un entier compris entre 60 et 900 secondes."
  }
}
