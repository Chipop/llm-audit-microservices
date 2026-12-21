# Prod: only released versions. Uptime SLA, nodes spread over zones.
module "aks" {
  source = "../../modules/aks"

  environment         = "prod"
  resource_group_name = var.resource_group_name
  sku_tier            = "Standard"
  node_vm_size        = "Standard_D4s_v5"
  node_min_count      = 2
  node_max_count      = 3
  zones               = ["1", "2", "3"]
}
