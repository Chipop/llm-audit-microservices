variable "resource_group_name" {
  description = "Existing resource group (exact name, as `az group list -o table` shows it). Set in terraform.tfvars."
  type        = string
}

variable "admin_cidrs" {
  description = "Addresses allowed to reach the Kubernetes API, e.g. [\"203.0.113.7/32\"]. Not committed: export TF_VAR_admin_cidrs='[\"x.x.x.x/32\"]'."
  type        = list(string)
  validation {
    condition     = length(var.admin_cidrs) > 0 && alltrue([for c in var.admin_cidrs : can(cidrhost(c, 0)) && !endswith(c, "/0")])
    error_message = "admin_cidrs needs at least one valid CIDR, and not /0."
  }
}

variable "cluster_name" {
  type    = string
  default = "llm-audit-aks"
}

variable "kubernetes_version" {
  description = "AKS minor version; patches are applied by the automatic upgrade channel."
  type        = string
  default     = "1.37"
}

variable "node_vm_size" {
  description = "Node size. Only the B-series has vCPU quota on this Azure for Students subscription."
  type        = string
  default     = "Standard_B2as_v2"
}

variable "node_min_count" {
  description = "Nodes kept when the cluster is quiet."
  type        = number
  default     = 1
}

variable "node_max_count" {
  description = "Most nodes the autoscaler may add. 3 x 2 vCPU = the 6 vCPU regional quota."
  type        = number
  default     = 3
}

variable "node_max_pods" {
  description = "Pods per node. AKS reserves 20 MB of memory per allowed pod, so a low value leaves more for the apps."
  type        = number
  default     = 60
}

variable "tags" {
  type    = map(string)
  default = { project = "llm-audit", managed-by = "terraform" }
}
