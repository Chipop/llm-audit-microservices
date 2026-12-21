output "vm_name" {
  value = azurerm_linux_virtual_machine.this.name
}

output "public_ip" {
  value = azurerm_public_ip.this.ip_address
}

output "admin_username" {
  value = var.admin_username
}

output "ssh" {
  value = "ssh ${var.admin_username}@${azurerm_public_ip.this.ip_address}"
}

output "fqdn" {
  description = "Public DNS name, when public_web is on."
  value       = azurerm_public_ip.this.fqdn
}
