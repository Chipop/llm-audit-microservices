terraform {
  required_version = ">= 1.9"
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 5.16"
    }
  }
  # Filled at init time: terraform init -backend-config=backend.hcl
  backend "azurerm" {}
}

# The subscription comes from ARM_SUBSCRIPTION_ID (see infra/README.md).
provider "azurerm" {
  features {}
}
