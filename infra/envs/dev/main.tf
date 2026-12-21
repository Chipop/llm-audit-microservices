# Dev: follows main. One 4 GiB VM with k3s, powered off every evening.
module "vm" {
  source = "../../modules/k3s-vm"

  environment         = "dev"
  resource_group_name = var.resource_group_name
  admin_cidrs         = var.admin_cidrs
  auto_shutdown_time  = "2000"
}
