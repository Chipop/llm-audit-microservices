# Infrastructure Azure (Terraform)

Un seul cluster AKS, `llm-audit-aks`, dans le groupe de ressources existant `academique` (Spain Central). Dev et prod y tournent côte à côte, dans les namespaces `llm-audit-dev` et `llm-audit-prod`. Terraform ne crée ni ne supprime le groupe : il le lit.

| Dossier | Contenu | État Terraform |
| --- | --- | --- |
| `bootstrap/` | Compte de stockage qui garde l'état Terraform | local (`terraform.tfstate`, ignoré par Git) |
| `aks/` | Le cluster AKS, son autoscaler de nœuds et l'accès administrateur | `aks.tfstate` dans le stockage |

Ce qui tourne dans le cluster (Argo CD, l'application, Traefik, la supervision) n'est pas géré ici : `scripts/bootstrap-cluster.sh` installe Argo CD, puis Argo CD applique `deploy/`.

## Le cluster

| Élément | Choix | Pourquoi |
| --- | --- | --- |
| Plan de contrôle | AKS, niveau Free, Kubernetes 1.37, correctifs automatiques (`patch`) | Gratuit ; Azure gère l'API, etcd et les mises à jour |
| Nœuds | Un pool `system` de `Standard_B2as_v2` (2 vCPU, 8 Gio), **de 1 à 3 nœuds** | Seule la série B a du quota sur l'abonnement Azure for Students ; 3 × 2 vCPU = le quota régional de 6 vCPU |
| Pods par nœud | 60 | AKS réserve 20 Mo de mémoire par pod autorisé : 60 au lieu de 250 rend environ 3,8 Go aux applications |
| Réseau | Azure CNI overlay avec Cilium | Applique les `NetworkPolicy` de l'application |
| API Kubernetes | Joignable seulement depuis `admin_cidrs` ; connexion Entra ID (`az login` + kubelogin), comptes locaux désactivés | Pas de certificat administrateur statique à protéger |
| Entrée web | Traefik (chart Helm, installé par Argo CD) derrière un load balancer Azure, nom `llm-audit-prod.spaincentral.cloudapp.azure.com`, certificat Let's Encrypt | Seuls l'application (dev et prod) et Grafana sont publics |

### Mise à l'échelle automatique

Deux étages travaillent ensemble :

1. **Pods (HPA).** `core-web` a un demi-CPU fixe. L'endpoint `/api/v1/load` coûte 10 ms de CPU par requête, donc un pod sature vers 50 requêtes par seconde. Le `HorizontalPodAutoscaler` ajoute des pods (de 1 à 6) dès que le CPU moyen dépasse 60 %, soit environ 30 req/s par pod.
2. **Nœuds (cluster autoscaler d'AKS).** Les pods qui ne trouvent plus de place restent `Pending` ; l'autoscaler ajoute alors un nœud (jusqu'à 3). Un nœud occupé à moins de 70 % de son CPU (en requêtes) pendant 5 minutes est vidé puis supprimé.

Au repos, le cluster tient sur 2 nœuds (dev, prod, supervision, Argo CD, Traefik et les composants d'AKS) ; le 3e sert à la charge.

## Coût

Prix catalogue Azure, Spain Central, en dollars US par mois.

| Élément | 2 nœuds (repos) | 3 nœuds (en charge tout le mois) |
| --- | --- | --- |
| Nœuds `Standard_B2as_v2` (71,39 $ chacun) | 142,78 | 214,17 |
| Disques système des nœuds (30 Go) | environ 10 | environ 15 |
| Disques des données (PostgreSQL ×2, Traefik, Grafana ; SSD standard) | environ 3 | environ 3 |
| IP publiques (entrées prod et dev, sortie du cluster) | 10,95 | 10,95 |
| Plan de contrôle AKS (Free), load balancer, réseau | 0 | 0 |
| **Total** | **environ 167** | **environ 243** |

Le 3e nœud n'est payé que pendant qu'il existe. Pour tout arrêter sans rien supprimer : `az aks stop -g academique -n llm-audit-aks` (seuls les disques et les IP restent facturés), puis `az aks start`.

## Prérequis

`az`, `terraform` (≥ 1.9), `kubectl`, `kubelogin`, `helm`. Puis, dans chaque terminal :

```bash
az login
export ARM_SUBSCRIPTION_ID=$(az account show --query id -o tsv)
export TF_VAR_admin_cidrs="[\"$(curl -s https://api.ipify.org)/32\"]"   # adresses autorisées sur l'API Kubernetes
```

Ajouter dans cette liste toute autre adresse à garder (par exemple `,\"41.92.109.72/32\"`) : Terraform remplace la liste entière. Si votre IP change (autre réseau), refaire l'export puis `terraform -chdir=infra/aks apply`.

## Première installation

```bash
# 1. Fournisseur Azure d'AKS (une seule fois par abonnement)
az provider register --namespace Microsoft.ContainerService

# 2. Stockage de l'état (une seule fois)
terraform -chdir=infra/bootstrap init
terraform -chdir=infra/bootstrap apply
terraform -chdir=infra/bootstrap output -raw backend_config   # nom du compte de stockage

# 3. Le cluster (environ 6 minutes)
cp infra/aks/backend.hcl.example infra/aks/backend.hcl   # y mettre storage_account_name
terraform -chdir=infra/aks init -backend-config=backend.hcl
terraform -chdir=infra/aks apply

# 4. kubectl vers le cluster, puis Argo CD et les secrets
./scripts/aks-connect.sh
export KUBECONFIG=~/.kube/llm-audit-aks.yaml
CLUSTER=aks ./scripts/bootstrap-cluster.sh
kubectl -n argocd get applications
```

Le script de bootstrap refuse de s'exécuter si le contexte `kubectl` n'est pas `llm-audit-aks`. Il garde les mots de passe déjà présents dans `.cluster-secrets-dev.env` et `.cluster-secrets-prod.env` (ignorés par Git, mode 600) et ajoute ceux qui manquent, dont `LOAD_TEST_TOKEN`.

## Test de charge

```bash
./scripts/load-test.sh dev                    # paliers 20 à 150 req/s, 60 s chacun
./scripts/load-test.sh dev "20,40,80,120,160" 120
```

Le script lance un Job dans le namespace (la commande `load_test` de l'image core), qui appelle `/api/v1/load` par le Service `core-web`, donc sur tous les pods. Pendant le test, il affiche les pods de l'HPA, les pods `Pending` et le nombre de nœuds ; à la fin, le débit obtenu et les latences de chaque palier. Le tableau Grafana LLM-Audit a une rangée « Autoscaling » qui montre la même chose.

Mesuré sur dev le 22/12/2026 (`./scripts/load-test.sh dev "20,40,80,120,160" 120`, 0 erreur sur 10 minutes) :

| Débit demandé | Débit obtenu | Latence p50 | Pods `core-web` | Nœuds | Ce qui se passe |
| --- | --- | --- | --- | --- | --- |
| 20 et 40 req/s | 20 et 40 req/s | 15 ms | 1 | 2 | Un pod suffit |
| 80 req/s | 43,5 req/s | 1,5 s | 1, puis 1 de plus `Pending` | 2 | Le pod sature ; l'HPA en demande un 2e, qui n'a pas de place |
| 120 req/s | 88 req/s | 0,7 s | 2 | 3 | L'autoscaler ajoute un nœud (environ 2 min 30) ; le 2e pod démarre dessus |
| 160 req/s | 172 req/s | 0,35 s | 4 | 3 | L'HPA passe à 4 pods, qui tiennent sur le nouveau nœud |

Le générateur limite le nombre de requêtes en vol (64) : quand les pods saturent, le débit obtenu plafonne et la latence monte, au lieu d'erreurs.

L'endpoint n'existe que pour qui envoie l'en-tête `X-Load-Token` égal au secret `LOAD_TEST_TOKEN` (sinon 404). La prod n'a cet endpoint qu'après la première release qui le contient.

## Exploitation

- **Accès** :

  | Quoi | Adresse |
  | --- | --- |
  | Application prod | https://llm-audit-prod.spaincentral.cloudapp.azure.com |
  | Application dev | https://llm-audit-dev.spaincentral.cloudapp.azure.com |
  | Grafana (dev et prod) | https://llm-audit-dev.spaincentral.cloudapp.azure.com/grafana |

  Prometheus et Argo CD restent privés : `kubectl -n argocd port-forward svc/argocd-server 8443:443`. Les `/metrics` publics répondent 403.

  Grafana : compte administrateur `GRAFANA_ADMIN_USER` / `GRAFANA_ADMIN_PASSWORD` de `.cluster-secrets-prod.env`. Pour les collègues, le compte `viewer` (lecture seule, `GRAFANA_VIEWER_PASSWORD`), créé ou réinitialisé par `./scripts/grafana-viewer.sh`. Après 5 mots de passe faux, Grafana bloque le compte 5 minutes. Le sélecteur « Environment » du tableau LLM-Audit choisit dev ou prod.
- **Voir l'autoscaling** : `kubectl get hpa -A`, `kubectl get nodes`, `kubectl -n kube-system describe cm cluster-autoscaler-status`.
- **Sauvegarde de la base** : `kubectl -n llm-audit-prod exec postgres-0 -- sh -c 'pg_dump -U "$POSTGRES_USER" -d llm_audit -Fc' > backups/prod.dump` ; restauration avec `pg_restore --clean --if-exists --no-owner --single-transaction` (`backups/` est ignoré par Git).
- **Changer la taille ou le nombre de nœuds** : `node_vm_size`, `node_min_count`, `node_max_count` dans `infra/aks/variables.tf`, puis `terraform apply`.
- **Tout supprimer** : `terraform -chdir=infra/aks destroy`. Le groupe `academique` et le stockage de l'état restent.
