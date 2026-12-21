variable "environment" {
  description = "dev or prod. Used in every resource name."
  type        = string
  validation {
    condition     = contains(["dev", "prod"], var.environment)
    error_message = "environment must be dev or prod."
  }
}

variable "resource_group_name" {
  description = "Existing resource group the VM goes in."
  type        = string
}

variable "location" {
  description = "Azure region. null uses the resource group's region."
  type        = string
  default     = null
}

variable "vm_size" {
  description = "Standard_B2as_v2: 2 vCPU, 8 GiB, offered to Azure for Students in spaincentral. 4 GiB (Standard_B2ls_v2) thrashes swap once the full stack runs."
  type        = string
  default     = "Standard_B2as_v2"
}

variable "os_disk_size_gb" {
  description = "OS disk size. Azure refuses less than the image (30 GB for Ubuntu); 20 and 30 GB are billed at the same 32 GB tier."
  type        = number
  default     = 30
}

variable "os_disk_type" {
  description = "Standard_LRS (HDD, cheapest), StandardSSD_LRS or Premium_LRS."
  type        = string
  default     = "Standard_LRS"
}

variable "admin_username" {
  type    = string
  default = "azureuser"
}

variable "ssh_public_key_path" {
  description = "Public key allowed to SSH in. No password login."
  type        = string
  default     = "~/.ssh/id_rsa.pub"
}

variable "admin_cidrs" {
  description = "Addresses allowed to SSH in, e.g. [\"203.0.113.7/32\"]. Never 0.0.0.0/0."
  type        = list(string)
  validation {
    condition     = length(var.admin_cidrs) > 0 && alltrue([for c in var.admin_cidrs : can(cidrhost(c, 0)) && !endswith(c, "/0")])
    error_message = "admin_cidrs needs at least one valid CIDR, and not /0."
  }
}

variable "public_web" {
  description = "Open HTTP/HTTPS to the internet, give the public IP a DNS name and run Traefik in k3s."
  type        = bool
  default     = false
}

variable "k3s_version" {
  description = "k3s release installed at first boot."
  type        = string
  default     = "v1.37.4+k3s1"
}

variable "swap_size_mb" {
  type    = number
  default = 2048
}

variable "auto_shutdown_time" {
  description = "Daily deallocation time, HHMM (e.g. \"2000\"). null: never. The VM does not start again by itself."
  type        = string
  default     = null
  validation {
    condition     = var.auto_shutdown_time == null || can(regex("^([01][0-9]|2[0-3])[0-5][0-9]$", var.auto_shutdown_time))
    error_message = "auto_shutdown_time must be HHMM, e.g. \"2000\"."
  }
}

variable "auto_shutdown_timezone" {
  description = "IANA time zone of auto_shutdown_time (systemd timer on the VM)."
  type        = string
  default     = "Africa/Casablanca"
}

variable "tags" {
  type    = map(string)
  default = {}
}
