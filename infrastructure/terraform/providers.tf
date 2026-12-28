provider "docker" {
  context = var.docker_context != null ? var.docker_context : (
    startswith(abspath(path.root), "/") ? "default" : "desktop-linux"
  )
}

provider "random" {}
