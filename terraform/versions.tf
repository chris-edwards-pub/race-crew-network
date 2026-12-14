terraform {
  required_version = ">= 1.10"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
    null = {
      source  = "hashicorp/null"
      version = "~> 3.0"
    }
  }

  # The state holds secrets (DB password, bucket keys): keep it encrypted, and
  # lock it with an S3 lock file (Terraform >= 1.10) so two runs can't write it
  # at once. The bucket itself is versioned, private and HTTPS-only (README).
  backend "s3" {
    bucket       = "race-crew-tfstate"
    key          = "lightsail/terraform.tfstate"
    region       = "us-east-1"
    encrypt      = true
    use_lockfile = true
  }
}

provider "aws" {
  region = var.aws_region
}
