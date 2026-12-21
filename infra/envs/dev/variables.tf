variable "resource_group_name" {
  description = "Existing resource group (exact name, as `az group list -o table` shows it). Set in terraform.tfvars."
  type        = string
}
