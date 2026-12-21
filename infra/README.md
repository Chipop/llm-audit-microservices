# Infrastructure Azure (Terraform)

Deux VM Linux, `llm-audit-dev` et `llm-audit-prod`, dans le groupe de ressources existant `academique` (Spain Central). Chacune fait tourner [k3s](https://k3s.io), un Kubernetes complet à un seul nœud. Terraform ne crée ni ne supprime le groupe : il le lit.

| Dossier | Contenu | État Terraform |
| --- | --- | --- |
| `bootstrap/` | Compte de stockage qui garde l'état des environnements | local (`terraform.tfstate`, ignoré par Git) |
| `modules/k3s-vm/` | Réseau, pare-feu (SSH seulement, depuis vos adresses), IP publique, VM Ubuntu Minimal avec swap et k3s installés au premier démarrage | — |
| `envs/dev/` | La VM dev, éteinte chaque soir à 20:00 (heure du Maroc) | `dev.tfstate` dans le stockage |
| `envs/prod/` | La VM prod, toujours allumée, publique en HTTPS (`public_web = true`) | `prod.tfstate` dans le stockage |

Ce qui tourne dans les clusters (Argo CD, l'application, la supervision) n'est pas géré ici : `scripts/bootstrap-cluster.sh` installe Argo CD, puis Argo CD applique `deploy/`.

## Choix et coût

| Élément | Choix | Pourquoi | Prix (Spain Central) |
| --- | --- | --- | --- |
| VM | `Standard_B2as_v2` : 2 vCPU, 8 Gio | La taille de 8 Gio proposée à l'abonnement Azure for Students dans cette région (sauf zone 2). 4 Gio ne suffit pas (voir plus bas) | 71,39 $/mois allumée en continu |
| Système | Ubuntu 24.04 LTS Minimal | Pas de licence, image plus petite que la version serveur | 0 $ |
| Disque | HDD standard (`Standard_LRS`), 30 Go | Le type le moins cher. Azure refuse un disque plus petit que l'image (30 Go pour Ubuntu) ; 20 et 30 Go sont facturés au même palier de 32 Go | 1,54 $/mois |
| IP publique | Standard, statique | Nécessaire pour SSH | 3,65 $/mois |
| Pare-feu, réseau, arrêt automatique | — | L'arrêt automatique d'Azure (DevTest Labs) n'existe pas en Spain Central : la VM dev se désalloue elle-même (voir Exploitation) | 0 $ |

Total : environ **76,60 $/mois pour prod**. Dev ne paie la VM que lorsqu'elle est allumée : à 9 h par jour en semaine, environ **24 $/mois**. Le disque et l'IP restent facturés quand une VM est éteinte.

Une VM éteinte par l'arrêt automatique ne redémarre pas seule : `az vm start -g academique -n llm-audit-dev`.

Pour passer au SSD si le disque est trop lent : `os_disk_type = "StandardSSD_LRS"` (2,40 $/mois).

### Mémoire : pourquoi 8 Gio

La pile complète (k3s, Argo CD, Prometheus et Grafana, PostgreSQL, les trois services dont deux chargent un modèle d'embedding d'environ 650 Mo chacun) dépasse 4 Gio.

Constaté sur dev en 4 Gio (`Standard_B2ls_v2`, 21/12/2026) : la mémoire disponible tombe sous 800 Mo, le swap sur le HDD sature le disque (file d'attente ≈ 65) et la VM ne répond plus, ni l'API Kubernetes ni SSH. Aucun pod n'est `OOMKilled` et le CPU n'est pas en cause (crédits B-series intacts) : tout ralentit jusqu'à s'arrêter. D'où 8 Gio.

Ce qui reste en place pour économiser la mémoire et le disque : k3s sans Traefik ni ServiceLB, Argo CD sans Dex, notifications ni ApplicationSet, Prometheus limité à 768 Mio et 2 Go de données, 2 Gio de swap en marge.

Changer de taille : `vm_size` dans `envs/<env>/main.tf` (ou le défaut du module), puis `terraform apply`. La VM est redimensionnée sur place, avec un redémarrage ; relancer ensuite `./scripts/vm-connect.sh <env>`.

## Prérequis

`az`, `terraform` (≥ 1.9), `kubectl`, `helm`, une clé SSH (`~/.ssh/id_rsa.pub` par défaut, variable `ssh_public_key_path`). Puis, dans chaque terminal :

```bash
az login
export ARM_SUBSCRIPTION_ID=$(az account show --query id -o tsv)
export TF_VAR_admin_cidrs="[\"$(curl -s https://api.ipify.org)/32\"]"   # votre IP, seule autorisée en SSH
```

Si votre IP change (autre réseau), refaire l'export puis `terraform apply` pour mettre à jour le pare-feu.

## Première installation

```bash
# 1. Stockage de l'état (une seule fois)
terraform -chdir=infra/bootstrap init
terraform -chdir=infra/bootstrap apply
terraform -chdir=infra/bootstrap output -raw backend_config   # nom du compte de stockage

# 2. La VM d'un environnement (dev, puis prod)
cp infra/envs/dev/backend.hcl.example infra/envs/dev/backend.hcl   # y mettre storage_account_name
terraform -chdir=infra/envs/dev init -backend-config=backend.hcl
terraform -chdir=infra/envs/dev apply

# 3. kubectl vers la VM (tunnel SSH), puis Argo CD et les secrets
./scripts/vm-connect.sh dev
export KUBECONFIG=~/.kube/llm-audit-dev.yaml
CLUSTER=vm ENV=dev ./scripts/bootstrap-cluster.sh
```

Même chose pour `prod`. Le premier démarrage (swap, k3s) prend quelques minutes ; `vm-connect.sh` l'attend. Le script de bootstrap refuse de s'exécuter si le contexte `kubectl` n'est pas `llm-audit-<env>`. Les mots de passe de chaque environnement sont dans `.cluster-secrets-<env>.env` (ignoré par Git).

L'API Kubernetes (port 6443) n'est jamais ouverte sur Internet : `vm-connect.sh` ouvre un tunnel SSH vers `127.0.0.1:16443` (dev) ou `127.0.0.1:26443` (prod). Après un redémarrage de votre machine ou de la VM, relancer `./scripts/vm-connect.sh <env>`.

## Accès public (prod)

`public_web = true` (prod seulement) :

- l'IP publique reçoit le nom gratuit `llm-audit-prod.spaincentral.cloudapp.azure.com` ;
- le pare-feu ouvre 80 et 443 à tout Internet (SSH reste limité à `admin_cidrs`) ;
- k3s active Traefik et ServiceLB, qui écoutent sur 80 et 443 de la VM ;
- Traefik obtient un certificat Let's Encrypt (défi TLS-ALPN sur 443) et redirige HTTP vers HTTPS (`deploy/argocd/envs/prod/traefik-config.yaml`) ;
- l'Ingress `deploy/overlays/prod/ingress.yaml` publie seulement l'application. Grafana, Prometheus et Argo CD restent privés.

Sur une VM existante, Terraform change la configuration de k3s par une *run command* (`k3s-config`), qui redémarre k3s ; les conteneurs continuent de tourner. Django n'accepte plus de connexion par `port-forward` en prod (cookies HTTPS seulement) : utiliser l'adresse publique.

## Exploitation

- **Accès à l'application** : avec le `KUBECONFIG` de l'environnement, les mêmes `kubectl port-forward` que sur minikube (voir le README principal).
- **Arrêt automatique (dev)** : un timer systemd sur la VM (`llm-audit-deallocate.timer`, 20:00 `Africa/Casablanca`) appelle l'action ARM *deallocate* avec l'identité managée de la VM, qui n'a de droits que sur elle-même. Désallouée, la VM ne coûte plus que le disque et l'IP. Vérifier : `ssh azureuser@<ip> systemctl list-timers llm-audit-deallocate.timer`. Sur une VM dev qui existait avant ce mécanisme, appliquer en deux fois : `terraform apply -target=module.vm.azurerm_linux_virtual_machine.this`, puis `terraform apply`.
- **Mise à jour de k3s** : sur la VM, relancer l'installeur avec la nouvelle version (`curl -sfL https://get.k3s.io | INSTALL_K3S_VERSION=vX.Y.Z+k3s1 sh -s - server`). Changer `k3s_version` dans Terraform ne touche pas une VM existante : cloud-init ne s'exécute qu'au premier démarrage, et la VM n'est jamais recréée pour ça.
- **Mises à jour Ubuntu** : les correctifs de sécurité s'installent seuls (`unattended-upgrades`). Un redémarrage reste manuel.
- **Sauvegarde** : les données de PostgreSQL sont sur le disque de la VM. Avant toute opération risquée : `az snapshot create -g academique -n llm-audit-prod-$(date +%F) --source llm-audit-prod-os`.
- **Tout supprimer** : `terraform -chdir=infra/envs/<env> destroy`. Le groupe `academique` reste.
