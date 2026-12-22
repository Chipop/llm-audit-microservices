output "cluster_name" {
  value = azurerm_kubernetes_cluster.this.name
}

output "node_resource_group" {
  value = azurerm_kubernetes_cluster.this.node_resource_group
}

output "get_credentials" {
  description = "Writes the kubeconfig; kubectl then signs in through az login (kubelogin)."
  value       = "az aks get-credentials -g ${var.resource_group_name} -n ${azurerm_kubernetes_cluster.this.name} -f ~/.kube/llm-audit-aks.yaml --overwrite-existing && kubelogin convert-kubeconfig -l azurecli --kubeconfig ~/.kube/llm-audit-aks.yaml"
}
