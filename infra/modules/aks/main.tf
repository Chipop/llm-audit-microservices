# One environment of LLM-Audit: an AKS cluster in an existing resource group.
# Everything inside the cluster (Argo CD, the application, monitoring) is
# installed by scripts/bootstrap-cluster.sh and then by Argo CD, not here.

terraform {
  required_version = ">= 1.9"
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 5.16"
    }
  }
}

data "azurerm_client_config" "current" {}

locals {
  name = "llm-audit-${var.environment}"
  tags = merge({ project = "llm-audit", environment = var.environment }, var.tags)
  # Whoever runs Terraform is cluster admin, unless admins are listed.
  admin_object_ids = length(var.admin_object_ids) > 0 ? var.admin_object_ids : [data.azurerm_client_config.current.object_id]
}

# Shared by every environment and the state storage: read, never created or deleted here.
data "azurerm_resource_group" "this" {
  name = var.resource_group_name
}

resource "azurerm_kubernetes_cluster" "this" {
  name                = local.name
  location            = coalesce(var.location, data.azurerm_resource_group.this.location)
  resource_group_name = data.azurerm_resource_group.this.name
  dns_prefix          = local.name
  kubernetes_version  = var.kubernetes_version
  sku_tier            = var.sku_tier

  automatic_upgrade_channel = "patch"
  node_os_upgrade_channel   = "NodeImage"

  # Sign-in with Microsoft Entra ID and Azure RBAC only: no static admin certificate.
  local_account_disabled = true
  azure_active_directory_role_based_access_control {
    tenant_id          = data.azurerm_client_config.current.tenant_id
    azure_rbac_enabled = true
  }

  default_node_pool {
    name                        = "system"
    vm_size                     = var.node_vm_size
    auto_scaling_enabled        = true
    min_count                   = var.node_min_count
    max_count                   = var.node_max_count
    zones                       = var.zones
    os_disk_size_gb             = 64
    temporary_name_for_rotation = "rotation"

    upgrade_settings {
      max_surge = "1"
    }
  }

  # Manual: the node pool above, scaled by the cluster autoscaler
  # (Auto would hand node choice to AKS node auto-provisioning).
  node_provisioning_profile {
    mode = "Manual"
  }

  identity {
    type = "SystemAssigned"
  }

  # Cilium enforces the NetworkPolicies of deploy/base/network-policy.yaml.
  network_profile {
    network_plugin      = "azure"
    network_plugin_mode = "overlay"
    network_data_plane  = "cilium"
    network_policy      = "cilium"
    load_balancer_sku   = "standard"
  }

  tags = local.tags

  lifecycle {
    # The cluster autoscaler owns the node count.
    ignore_changes = [default_node_pool[0].node_count]
  }
}

resource "azurerm_role_assignment" "cluster_admin" {
  for_each             = toset(local.admin_object_ids)
  scope                = azurerm_kubernetes_cluster.this.id
  role_definition_name = "Azure Kubernetes Service RBAC Cluster Admin"
  principal_id         = each.value
}
