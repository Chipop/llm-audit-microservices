# Dev: follows main. One node, no SLA, smallest cost.
module "aks" {
  source = "../../modules/aks"

  environment         = "dev"
  resource_group_name = var.resource_group_name
  sku_tier            = "Free"
  node_vm_size        = "Standard_D4s_v5"
  node_min_count      = 1
  node_max_count      = 2
}
