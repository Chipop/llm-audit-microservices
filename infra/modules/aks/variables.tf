variable "environment" {
  description = "dev or prod. Used in every resource name."
  type        = string
  validation {
    condition     = contains(["dev", "prod"], var.environment)
    error_message = "environment must be dev or prod."
  }
}

variable "resource_group_name" {
  description = "Existing resource group the cluster goes in."
  type        = string
}

variable "location" {
  description = "Azure region. null uses the resource group's region."
  type        = string
  default     = null
}

variable "kubernetes_version" {
  description = "AKS version. null takes the current default; patches are applied automatically."
  type        = string
  default     = null
}

variable "sku_tier" {
  description = "Free (no SLA) or Standard (uptime SLA, billed per hour)."
  type        = string
  default     = "Free"
}

variable "node_vm_size" {
  description = "VM size of the nodes. The whole stack requests about 2 vCPU and 5 GiB."
  type        = string
  default     = "Standard_D4s_v5"
}

variable "node_min_count" {
  type    = number
  default = 1
}

variable "node_max_count" {
  type    = number
  default = 2
}

variable "zones" {
  description = "Availability zones of the nodes. null places them without zones."
  type        = list(string)
  default     = null
}

variable "admin_object_ids" {
  description = "Entra ID object ids given cluster admin. Empty: whoever runs Terraform."
  type        = list(string)
  default     = []
}

variable "tags" {
  type    = map(string)
  default = {}
}
