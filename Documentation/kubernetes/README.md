# Kubernetes on Hawkfield

Three nodes, each a control plane, an etcd member and a worker. There is one VM on each Proxmox host,
so losing a host loses one node and the other two carry on.

| Node | Host | Address |
|---|---|---|
| k8s-hawk-4 | hawk01 | 10.1.2.104 |
| k8s-hawk-5 | hawk02 | 10.1.2.105 |
| k8s-hawk-6 | hawk03 | 10.1.2.106 |

App data is on hawkstore over NFS, not on the nodes. The nodes hold only Kubernetes itself, container
images and etcd.

## What builds what

| Layer | Tool | Where |
|---|---|---|
| VMs | Terraform | `terraform/hawkfield-kubernetes` |
| Kubernetes, etcd, containerd, Calico, kube-proxy, CoreDNS | Kubespray | `Ansible/kubernetes*.yml` |
| Everything inside the cluster | Flux | `kubernetes/flux/clusters/hawkfield` |

## Where versions are pinned

| What | File | Who updates it |
|---|---|---|
| Kubespray | `Ansible/galaxy-requirements.yml` | Renovate opens a PR. It never merges itself |
| Kubernetes | `kube_version` in `Ansible/inventory/group_vars/hawkfield.yml` | By hand, on the same branch |
| Ansible for Kubespray | `Ansible/requirements-kubespray.txt` | By hand, to match that Kubespray release |
| etcd, containerd, Calico | Not pinned here | Kubespray's own defaults |
| Flux controllers | `kubernetes/flux/clusters/hawkfield/flux-system/gotk-components.yaml` | By hand, see [versions.md](versions.md#flux) |
| Flux CLI on the nodes | `flux_version` in `Ansible/group_vars/kubernetes.yml` | By hand, with the controllers |
| Charts and images | `kubernetes/flux` | Renovate |

Kubespray only reads settings from `Ansible/inventory/group_vars`. It ignores `Ansible/group_vars`.

## Keeping it current

The targets were agreed in [#670](https://github.com/clincha-org/clincha/issues/670). Kubespray sets
the pace, so being one or two minor versions behind upstream is normal.

| | Target |
|---|---|
| Minor versions | Within 30 days of the Kubespray release that supports them |
| Patch versions | Monthly, to the newest patch a released Kubespray supports |
| Support | At least 60 days left |
| OS updates | Rebooted within 14 days |

| When | What | How |
|---|---|---|
| Weekly | Compare versions with the targets | Automatic. `kubernetes-versions.yaml` opens one issue if a target is missed |
| Monthly | Reboot nodes that have an update waiting | Run `kubernetes-reboot.yaml`. An alert fires after 14 days |
| Each Kubespray release | Upgrade | [Upgrade runbook](../runbooks/kubernetes-upgrade.md) |
| Twice a year | Rehearse the etcd restore and review the targets | [etcd runbook](../runbooks/etcd-backup.md) |

## Runbooks

- [Upgrade Kubernetes](../runbooks/kubernetes-upgrade.md)
- [Upkeep alerts: certificates, mixed versions, overdue reboots](../runbooks/node-upkeep.md)
- [Replace a node](../runbooks/node-replacement.md)
- [Back up and restore etcd](../runbooks/etcd-backup.md)
- [Rebuild after losing the whole cluster](../runbooks/cluster-loss.md)
- [Component versions](versions.md)

The upgrade and reboot playbooks assume every node is a control plane node. A plain worker would fail
the health check, because it has no etcd or admin kubeconfig.
