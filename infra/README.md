# Infrastructure Azure (Terraform)

Deux clusters AKS, `llm-audit-dev` et `llm-audit-prod`, dans le groupe de ressources existant `academique`. Terraform ne crée ni ne supprime ce groupe : il le lit.

| Dossier | Contenu | État Terraform |
| --- | --- | --- |
| `bootstrap/` | Compte de stockage qui garde l'état des environnements | local (`terraform.tfstate`, ignoré par Git) |
| `modules/aks/` | Un cluster AKS : Entra ID + Azure RBAC, Cilium (applique les `NetworkPolicy`), autoscaler, mises à jour de correctifs automatiques | — |
| `envs/dev/` | 1 à 2 nœuds `Standard_D4s_v5`, niveau `Free` | `dev.tfstate` dans le stockage |
| `envs/prod/` | 2 à 3 nœuds répartis sur 3 zones, niveau `Standard` (SLA, payant) | `prod.tfstate` dans le stockage |

Ce qui tourne dans les clusters (Argo CD, l'application, la supervision) n'est pas géré ici : `scripts/bootstrap-cluster.sh` installe Argo CD, puis Argo CD applique `deploy/`.

## Prérequis

`az`, `terraform` (≥ 1.9), `kubectl`, `kubelogin`, `helm`. Puis :

```bash
az login
export ARM_SUBSCRIPTION_ID=$(az account show --query id -o tsv)
```

Le compte doit pouvoir créer des ressources et des attributions de rôle dans `academique` (rôle Owner, ou Contributor + User Access Administrator).

## Première installation

```bash
# 1. Stockage de l'état (une seule fois)
terraform -chdir=infra/bootstrap init
terraform -chdir=infra/bootstrap apply
terraform -chdir=infra/bootstrap output -raw backend_config   # nom du compte de stockage

# 2. Un environnement (dev, puis prod)
cp infra/envs/dev/backend.hcl.example infra/envs/dev/backend.hcl   # y mettre storage_account_name
terraform -chdir=infra/envs/dev init -backend-config=backend.hcl
terraform -chdir=infra/envs/dev apply

# 3. Accès au cluster, puis Argo CD et les secrets
eval "$(terraform -chdir=infra/envs/dev output -raw get_credentials)"
CLUSTER=aks ENV=dev ./scripts/bootstrap-cluster.sh
```

Même chose pour `prod`. Le script refuse de s'exécuter si le contexte `kubectl` n'est pas `llm-audit-<env>`. Les mots de passe de chaque environnement sont dans `.cluster-secrets-<env>.env` (ignoré par Git).

## Coût et quotas

- Les nœuds sont facturés à l'heure, même sans trafic. Dev : 1 VM D4s_v5. Prod : 2 VM minimum, plus le niveau `Standard` (environ 0,10 $/h pour le plan de contrôle).
- Un abonnement universitaire a souvent un quota de vCPU par région et des régions autorisées limitées. Vérifier avant `apply` :
  `az vm list-usage --location <région> -o table` (dev + prod demandent 12 vCPU au départ, 20 au maximum).
- Pour réduire : `node_vm_size` plus petit, `sku_tier = "Free"` et `zones` retiré en prod, ou `az aks stop` hors des démonstrations.
- Pour tout supprimer : `terraform -chdir=infra/envs/<env> destroy`. Le groupe `academique` reste.
