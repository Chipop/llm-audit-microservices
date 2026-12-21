output "public_ip" {
  value = module.vm.public_ip
}

output "admin_username" {
  value = module.vm.admin_username
}

output "ssh" {
  value = module.vm.ssh
}

output "fqdn" {
  value = module.vm.fqdn
}
