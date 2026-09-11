terraform {
  required_version = ">= 1.5"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.60"
    }
  }

  # State local, en el disco del autor. No hay bucket de state remoto ni tabla de
  # locking: es un stack de un solo operador y agregarlos implicaria bootstrap
  # circular (crear el bucket de state con Terraform antes de tener state).
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = var.tags_comunes
  }
}

data "aws_caller_identity" "current" {}
