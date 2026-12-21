variable "resource_group_name" {
  description = "Existing resource group (exact name, as `az group list -o table` shows it). Set in terraform.tfvars."
  type        = string
}

variable "admin_cidrs" {
  description = "Your public IP as a /32, allowed to SSH in. Not committed: export TF_VAR_admin_cidrs='[\"x.x.x.x/32\"]'."
  type        = list(string)
}
