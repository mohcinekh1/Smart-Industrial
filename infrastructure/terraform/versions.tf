terraform {
  required_version = "~> 1.17.0"

  backend "local" {
    path          = ".local/terraform.tfstate"
    workspace_dir = ".local/workspaces"
  }

  required_providers {
    docker = {
      source  = "kreuzwerker/docker"
      version = "4.7.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "3.9.1"
    }
  }
}
