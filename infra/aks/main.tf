# One AKS cluster for dev and prod (namespaces llm-audit-dev and llm-audit-prod).
#
# The node pool autoscales from node_min_count to node_max_count: when pods
# cannot be scheduled (for example core-web scaled out by its HPA under load),
# the cluster autoscaler adds a node; when nodes stay underused, it removes them.
# Argo CD, installed by scripts/bootstrap-cluster.sh, deploys everything else.

data "azurerm_resource_group" "this" {
  name = var.resource_group_name
}

data "azurerm_client_config" "current" {}

resource "azurerm_kubernetes_cluster" "this" {
  name                = var.cluster_name
  location            = data.azurerm_resource_group.this.location
  resource_group_name = data.azurerm_resource_group.this.name
  dns_prefix          = var.cluster_name
  kubernetes_version  = var.kubernetes_version
  sku_tier            = "Free"
  node_resource_group = "${var.resource_group_name}-${var.cluster_name}-nodes"

  # Kubernetes API: only from the admin addresses. Sign-in with Entra ID
  # (az login + kubelogin); no static admin certificate.
  api_server_access_profile {
    authorized_ip_ranges = var.admin_cidrs
  }
  local_account_disabled            = true
  role_based_access_control_enabled = true
  azure_active_directory_role_based_access_control {
    azure_rbac_enabled = true
    tenant_id          = data.azurerm_client_config.current.tenant_id
  }

  automatic_upgrade_channel = "patch"
  node_os_upgrade_channel   = "NodeImage"

  default_node_pool {
    name                        = "system"
    vm_size                     = var.node_vm_size
    auto_scaling_enabled        = true
    min_count                   = var.node_min_count
    max_count                   = var.node_max_count
    max_pods                    = var.node_max_pods
    os_disk_size_gb             = 30
    os_sku                      = "Ubuntu"
    temporary_name_for_rotation = "systemtmp"
    # An upgrade adds one extra node at a time. At 3 nodes the vCPU quota has
    # no room for it: an upgrade then waits until the cluster scales down.
    upgrade_settings {
      max_surge = "1"
    }
    tags = var.tags
  }

  # Nodes come from the autoscaler of this pool, not from node auto-provisioning.
  node_provisioning_profile {
    mode = "Manual"
  }

  # React within minutes, so a load test shows nodes coming and going. A node
  # under 70 % of its CPU requested is drained: the quiet cluster settles on
  # 2 nodes, leaving the 3rd for load.
  auto_scaler_profile {
    scan_interval                    = "10s"
    scale_down_delay_after_add       = "5m"
    scale_down_unneeded              = "5m"
    scale_down_utilization_threshold = "0.7"
  }

  # Azure CNI overlay with Cilium: enforces the app's NetworkPolicies.
  network_profile {
    network_plugin      = "azure"
    network_plugin_mode = "overlay"
    network_data_plane  = "cilium"
    network_policy      = "cilium"
    load_balancer_sku   = "standard"
  }

  identity {
    type = "SystemAssigned"
  }

  tags = var.tags

  lifecycle {
    # The autoscaler owns the current node count.
    ignore_changes = [default_node_pool[0].node_count]
  }
}

# The person running Terraform administers the cluster through Entra ID.
resource "azurerm_role_assignment" "cluster_admin" {
  scope                = azurerm_kubernetes_cluster.this.id
  role_definition_name = "Azure Kubernetes Service RBAC Cluster Admin"
  principal_id         = data.azurerm_client_config.current.object_id
}
