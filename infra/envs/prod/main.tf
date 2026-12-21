# Prod: only released versions. One 8 GiB VM with k3s, always on.
module "vm" {
  source = "../../modules/k3s-vm"

  environment         = "prod"
  resource_group_name = var.resource_group_name
  admin_cidrs         = var.admin_cidrs
  # https://llm-audit-prod.spaincentral.cloudapp.azure.com
  public_web = true
}
