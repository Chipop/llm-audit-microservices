# Run once, before the environments: the storage account that holds their
# Terraform state. Its own state stays local (infra/bootstrap/terraform.tfstate,
# ignored by Git): it only describes this storage account.

terraform {
  required_version = ">= 1.9"
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 5.16"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.9"
    }
  }
}

provider "azurerm" {
  features {}
}

variable "resource_group_name" {
  description = "Existing resource group that holds everything (exact name, as `az group list -o table` shows it)."
  type        = string
}

# Storage account names are global across Azure: a random suffix avoids clashes.
resource "random_string" "suffix" {
  length  = 6
  upper   = false
  special = false
}

# The resource group already exists: it is read, never created or deleted here.
data "azurerm_resource_group" "this" {
  name = var.resource_group_name
}

resource "azurerm_storage_account" "tfstate" {
  name                            = "llmaudittf${random_string.suffix.result}"
  resource_group_name             = data.azurerm_resource_group.this.name
  location                        = data.azurerm_resource_group.this.location
  account_tier                    = "Standard"
  account_replication_type        = "LRS"
  min_tls_version                 = "TLS1_2"
  allow_nested_items_to_be_public = false

  blob_properties {
    # Every state write is kept, so a broken state can be restored.
    versioning_enabled = true
    delete_retention_policy {
      days = 30
    }
  }

  tags = { project = "llm-audit", purpose = "terraform-state" }
}

resource "azurerm_storage_container" "tfstate" {
  name               = "tfstate"
  storage_account_id = azurerm_storage_account.tfstate.id
}

output "backend_config" {
  description = "Paste into infra/envs/<env>/backend.hcl"
  value       = <<-EOT
    resource_group_name  = "${data.azurerm_resource_group.this.name}"
    storage_account_name = "${azurerm_storage_account.tfstate.name}"
    container_name       = "${azurerm_storage_container.tfstate.name}"
  EOT
}
