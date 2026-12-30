# Runbook: rebuilding Hawkfield after losing the whole cluster

**Only for when all three nodes are gone for good.** This has never been run end to end.

| What happened | Use instead |
|---|---|
| One node is broken | [Replace the node](node-replacement.md) |
| The nodes are fine but etcd lost quorum or its data is wrong | [Restore etcd](etcd-backup.md#restore-the-live-cluster) |
| A site power cut | Start the VMs and wait. Nothing needs rebuilding |

No etcd snapshot is needed. Checked on 2026-12-30: everything in the cluster comes from this repo, the
repos Flux follows, or Ansible Vault, and cert-manager reissues the certificates. App data is on
hawkstore. Do not restore a snapshot onto new nodes: they have a new certificate authority and
signing keys, which do not match the ones the snapshot was taken with.

## Before you start

- hawkstore is up and its pools are unlocked. It holds app data and the Terraform state.
- At least two Proxmox hosts work, and preferably all three.
- Each host still has the `ubuntu2404` template. If not, run the **Packer Build** workflow.
- You have the `Ansible vault` and `RustFS - Kubeconfig (CI)` items from Bitwarden.

## 1. Create the VMs

1. Make sure the old VMs (117 on hawk01, 115 on hawk02, 116 on hawk03) are really beyond repair, then
   delete what is left of them on each host with `qm destroy <vmid> --purge`. **This cannot be undone.**
2. Run the **Terraform Apply** workflow. It recreates the missing VMs with the same names and addresses.
   It also applies the other sites, with no approval step, so check no unrelated Terraform change is
   waiting.
3. Run the **Ansible Base** workflow to create the user accounts, and check you can SSH to all three.

If a host is dead, take its node out of `terraform/hawkfield-kubernetes/main.tf` and
`Ansible/inventory/hawkfield.nodes.yml` first. etcd needs an odd number of members, so build one node
and add the others later, rather than building two.

## 2. Install Kubernetes and Flux

From `Ansible/`, in a virtualenv with `requirements-kubespray.txt` and the collections from
`galaxy-requirements.yml`:

```bash
export RUSTFS_KUBECONFIG_ACCESS_KEY=... RUSTFS_KUBECONFIG_SECRET_KEY=...
ansible-playbook kubernetes.yml -i inventory/hawkfield.nodes.yml --become \
  --vault-password-file vault -e '{"ansible_user": "<you>", "ansible_ssh_pass": null}'
```

Use that inventory, not `hawkfield.proxmox.yml`, which names the etcd members differently.

This installs Kubernetes, the etcd backup job and node metrics, then gives Flux its keys and starts it.
The last step uploads the new kubeconfig to RustFS as `hawkfield.conf`. It also leaves a copy in
`/tmp/kubeconfig` on your machine: delete it. Every older kubeconfig stops working.

## 3. Wait for Flux

```bash
kubectl get kustomizations,helmreleases -A
kubectl get certificates -A
```

Flux installs apps in dependency order, and every image has to be pulled again. About 30 certificates are
requested from Let's Encrypt at once. Rebuilding repeatedly in one week can hit its limit on
duplicate certificates, which is 5 a week for each name.

## 4. Check

Use the checks in [kubernetes-upgrade.md](kubernetes-upgrade.md#check), and also:

- Each app shows its old data, not a first-run setup page. If one does not, stop it before it writes
  anything and check its NFS mount.
- `sudo systemctl start etcd-backup` works on every node.
- Only `Watchdog` is firing.
