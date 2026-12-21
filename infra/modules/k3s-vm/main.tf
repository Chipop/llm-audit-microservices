# One environment of LLM-Audit: a single Linux VM running k3s, in an existing
# resource group. Everything inside the cluster (Argo CD, the application,
# monitoring) is installed by scripts/bootstrap-cluster.sh and then by Argo CD.
#
# SSH (22) is open only from admin_cidrs. With public_web, HTTP and HTTPS (80, 443)
# are open to everyone, served by Traefik with a Let's Encrypt certificate.
# The Kubernetes API (6443) stays closed: scripts/vm-connect.sh reaches it
# through an SSH tunnel.

terraform {
  required_version = ">= 1.9"
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 5.16"
    }
  }
}

locals {
  name     = "llm-audit-${var.environment}"
  location = coalesce(var.location, data.azurerm_resource_group.this.location)
  tags     = merge({ project = "llm-audit", environment = var.environment }, var.tags)

  auto_shutdown = var.auto_shutdown_time != null

  k3s_config = templatefile("${path.module}/k3s-config.yaml.tftpl", { public_web = var.public_web })
}

# Shared by every environment and the state storage: read, never created or deleted here.
data "azurerm_resource_group" "this" {
  name = var.resource_group_name
}

resource "azurerm_virtual_network" "this" {
  name                = "${local.name}-vnet"
  location            = local.location
  resource_group_name = data.azurerm_resource_group.this.name
  address_space       = ["10.10.0.0/24"]
  tags                = local.tags
}

resource "azurerm_subnet" "this" {
  name                 = "default"
  resource_group_name  = data.azurerm_resource_group.this.name
  virtual_network_name = azurerm_virtual_network.this.name
  address_prefixes     = ["10.10.0.0/26"]
}

resource "azurerm_network_security_group" "this" {
  name                = "${local.name}-nsg"
  location            = local.location
  resource_group_name = data.azurerm_resource_group.this.name
  tags                = local.tags

  security_rule {
    name                       = "ssh-from-admins"
    priority                   = 100
    direction                  = "Inbound"
    access                     = "Allow"
    protocol                   = "Tcp"
    source_port_range          = "*"
    destination_port_range     = "22"
    source_address_prefixes    = var.admin_cidrs
    destination_address_prefix = "*"
  }

  dynamic "security_rule" {
    for_each = var.public_web ? { http = ["80", 110], https = ["443", 120] } : {}
    content {
      name                       = "${security_rule.key}-from-internet"
      priority                   = security_rule.value[1]
      direction                  = "Inbound"
      access                     = "Allow"
      protocol                   = "Tcp"
      source_port_range          = "*"
      destination_port_range     = security_rule.value[0]
      source_address_prefix      = "Internet"
      destination_address_prefix = "*"
    }
  }
}

resource "azurerm_subnet_network_security_group_association" "this" {
  subnet_id                 = azurerm_subnet.this.id
  network_security_group_id = azurerm_network_security_group.this.id
}

resource "azurerm_public_ip" "this" {
  name                = "${local.name}-ip"
  location            = local.location
  resource_group_name = data.azurerm_resource_group.this.name
  allocation_method   = "Static"
  sku                 = "Standard"
  # Free DNS name: <name>.<region>.cloudapp.azure.com
  domain_name_label = var.public_web ? local.name : null
  tags              = local.tags
}

resource "azurerm_network_interface" "this" {
  name                = "${local.name}-nic"
  location            = local.location
  resource_group_name = data.azurerm_resource_group.this.name
  tags                = local.tags

  ip_configuration {
    name                          = "primary"
    subnet_id                     = azurerm_subnet.this.id
    private_ip_address_allocation = "Dynamic"
    public_ip_address_id          = azurerm_public_ip.this.id
  }
}

resource "azurerm_linux_virtual_machine" "this" {
  name                  = local.name
  location              = local.location
  resource_group_name   = data.azurerm_resource_group.this.name
  size                  = var.vm_size
  admin_username        = var.admin_username
  network_interface_ids = [azurerm_network_interface.this.id]

  disable_password_authentication = true
  admin_ssh_key {
    username   = var.admin_username
    public_key = file(pathexpand(var.ssh_public_key_path))
  }

  os_disk {
    name                 = "${local.name}-os"
    caching              = "ReadWrite"
    storage_account_type = var.os_disk_type
    disk_size_gb         = var.os_disk_size_gb
  }

  # Ubuntu Minimal: no licence cost, smaller than the server image.
  source_image_reference {
    publisher = "Canonical"
    offer     = "ubuntu-24_04-lts"
    sku       = "minimal"
    version   = "latest"
  }

  custom_data = base64encode(templatefile("${path.module}/cloud-init.yaml.tftpl", {
    k3s_version  = var.k3s_version
    k3s_url_tag  = replace(var.k3s_version, "+", "%2B")
    swap_size_mb = var.swap_size_mb
    k3s_config   = local.k3s_config
  }))

  # Managed boot diagnostics: enables the serial console if SSH breaks.
  boot_diagnostics {}

  # Only used by the auto-shutdown below, to deallocate itself.
  dynamic "identity" {
    for_each = local.auto_shutdown ? [1] : []
    content {
      type = "SystemAssigned"
    }
  }

  tags = local.tags

  lifecycle {
    # cloud-init only runs at first boot. Changing it must not rebuild the VM
    # (that would wipe the cluster and the database): upgrade k3s in place instead.
    ignore_changes = [custom_data]
  }
}

# Daily auto-shutdown. Azure's free schedule (Microsoft.DevTestLab/schedules) is not
# offered in spaincentral and must sit in the VM's region, so the VM does it itself:
# a systemd timer calls the ARM "deallocate" action with the VM's managed identity,
# which may manage this VM only. Deallocated: compute billing stops.
resource "azurerm_role_assignment" "self_deallocate" {
  count                = local.auto_shutdown ? 1 : 0
  scope                = azurerm_linux_virtual_machine.this.id
  role_definition_name = "Virtual Machine Contributor"
  principal_id         = azurerm_linux_virtual_machine.this.identity[0].principal_id
  principal_type       = "ServicePrincipal"
}

resource "azurerm_virtual_machine_run_command" "auto_shutdown" {
  count              = local.auto_shutdown ? 1 : 0
  name               = "auto-shutdown"
  location           = local.location
  virtual_machine_id = azurerm_linux_virtual_machine.this.id
  tags               = local.tags

  source {
    script = templatefile("${path.module}/auto-shutdown.sh.tftpl", {
      shutdown_time = "${substr(var.auto_shutdown_time, 0, 2)}:${substr(var.auto_shutdown_time, 2, 2)}"
      timezone      = var.auto_shutdown_timezone
    })
  }

  depends_on = [azurerm_role_assignment.self_deallocate]
}

# Keeps the k3s config of an existing VM in step with Terraform (public_web turns
# Traefik and ServiceLB on or off). After the auto-shutdown run command: one at a time.
resource "azurerm_virtual_machine_run_command" "k3s_config" {
  name               = "k3s-config"
  location           = local.location
  virtual_machine_id = azurerm_linux_virtual_machine.this.id
  tags               = local.tags

  source {
    script = templatefile("${path.module}/k3s-config.sh.tftpl", { k3s_config = local.k3s_config })
  }

  depends_on = [azurerm_virtual_machine_run_command.auto_shutdown]
}
