# Runbook: replacing a Kubernetes node on Hawkfield

Builds a new VM beside the old one, joins it, then removes the old one. etcd goes from three members
to four and back. Allow about an hour, plus 30 minutes before starting another node.

Used three times on 2026-12-30, to replace all three nodes. Expect apps on the drained node to be down
for up to 4 minutes while images pull. The final Kubespray run took most apps down for another 30 to 60
seconds the second time. The third time the node grace period was raised first, and no app went down.

Replace **one node at a time**, and never run it with fewer than three healthy etcd members. Avoid
02:00 to 02:20 UTC, when UniFi devices install updates and reboot.

## Before you start

- The new VM needs its own name, VMID and IP, because both run at once.
- **Terraform must not manage the old VM.** Any push that touches `terraform/` starts a stopped VM
  that is still in its state. Drop it with a `removed` block (`destroy = false`) and merge that first.
- The host needs memory for both VMs. A new node used 16 GB within half an hour.
- On hawk01 and hawk03, `local-lvm` is small. If the thin pool fills, every VM on the host stops.
  Run `fstrim /` on the old node first, and watch `lvs pve`.
- Building the VM on the same drive as a running node can stall etcd. On 2026-12-30 it held up the
  etcd leader for 5 seconds. Move the leader to another host first with `etcdctl move-leader`.

## Build the VM

On the Proxmox host. The settings must match `terraform/hawkfield-kubernetes`:

```bash
qm clone <template> <vmid> --name <new> --full 1 --storage <pool>
qm set <vmid> --cores 10 --cpu host --memory 32768 --balloon 0 --agent 1 \
  --scsihw virtio-scsi-single --onboot 1 --boot 'order=virtio0;ide2;net0' \
  --bios seabios --description 'Managed by Terraform.'
qm set <vmid> --net0 virtio,bridge=vmbr1,mtu=1,queues=10
qm set <vmid> --virtio0 <pool>:vm-<vmid>-disk-0,discard=on,iothread=1
qm disk resize <vmid> virtio0 80G
qm set <vmid> --delete ide0,ide2,ide3
qm set <vmid> --ide2 local-lvm:cloudinit --ipconfig0 ip=<ip>/24,gw=10.1.2.1
qm set <vmid> --tags 'base;kubernetes;kubernetes_master;kubernetes_worker'
qm start <vmid>
```

The template has its own cloud-init drive on `ide0`, which is why the old drives are deleted. The
hourly `base` workflow creates the user accounts, so wait for one to finish.

**Test the disk before joining.** etcd syncs every write, and a worn SSD can look fine until then:

```bash
sudo apt-get install -y fio
sudo fio --name=etcd --directory=/var/lib --rw=write --ioengine=sync --fdatasync=1 --bs=2300 --size=22m
sudo rm /var/lib/etcd.0.0
```

The 99th percentile sync time should be under 10 ms. Do not join a node that is well over it.

Then run it again during a large write, which is what an image pull looks like:

```bash
sudo dd if=/dev/urandom of=/var/lib/fill bs=1M count=4096 conv=fdatasync &
sudo fio --name=etcd --directory=/var/lib --rw=write --ioengine=sync --fdatasync=1 --bs=2300 --size=22m
wait; sudo rm /var/lib/etcd.0.0 /var/lib/fill
```

hawk03's `fast` pool passed the first test at 1.6 ms, then had syncs waiting up to 3.9 seconds in this
one. If you write your own test, use a named file. On ZFS, syncing a deleted file does nothing, so
Python's `TemporaryFile` reports 0 ms on any drive.

## Join

1. Add the new IP to the `etcd-backup` NFS export on hawkstore.
2. Check all nodes are `Ready`, etcd is healthy, Flux and pods are settled and only `Watchdog` fires.
   Run `sudo systemctl start etcd-backup` on a node that is staying.
3. In `Ansible/inventory/hawkfield.nodes.yml`, add the new node **at the end** of every group, with an
   unused `etcd_member_name`. Keep the old node. If the old node is first, move it so that another
   existing node is first: Kubespray cannot remove the first one.
4. From `Ansible/`, in the Kubespray virtualenv:
   ```bash
   ansible-playbook kubernetes-nodes.yml -i inventory/hawkfield.nodes.yml --become --forks 1 \
     -e '{"ansible_user": "<you>", "ansible_ssh_pass": null, "ignore_assert_errors": true}'
   ```

`--forks 1` matters. With four members Kubespray would restart two at once, and etcd would lose
quorum. `ignore_assert_errors` allows the even number of members.

Three ignored `fatal` lines about etcd on the new node are normal. Then check that there are four
`Ready` nodes and four etcd members, and that pods on the new node can use DNS and reach other nodes.

## Raise the node grace period

The final Kubespray run restarts each API server, and each kubelet only talks to its own. That takes
about 40 seconds, which is also the node grace period, so a node can go `NotReady` and have its apps
return 503 although they are still running. Raise the period to 2 minutes for the swap. While it is
raised, Kubernetes takes longer to notice a node that really has failed.

Before joining, on one control plane node at a time:

```bash
f=/etc/kubernetes/manifests/kube-controller-manager.yaml
sudo cp -p $f /etc/kubernetes/kcm.new
sudo sed -i 's/node-monitor-grace-period=40s/node-monitor-grace-period=2m/' /etc/kubernetes/kcm.new
sudo mv /etc/kubernetes/kcm.new $f
ps -eo args | grep -o '[n]ode-monitor-grace-period=.*' | cut -d' ' -f1
```

This restarts only the controller manager. Letting Kubespray apply the setting would restart the API
servers too. Add `"kube_controller_node_monitor_grace_period": "2m"` to the `-e` JSON of both
`kubernetes-nodes.yml` runs so that they keep it, and do not commit it. The new node joins with 40s, so
change that one after the join.

After the final run, put 40s back the same way on every node. Also change it in the `kubeadm-config`
ConfigMap in `kube-system`, or the next node to join gets 2 minutes. If you stop early, put it back
first.

## Remove the old node

1. Check nobody is watching Plex or playing Factorio, then drain it and let everything settle:
   ```bash
   kubectl drain <old> --ignore-daemonsets --delete-emptydir-data
   ```
   If the host's `local-lvm` is tight, cordon the new node first so images do not land on it, and
   uncordon it once the old node is wiped and trimmed.
2. With the old node still in the inventory:
   ```bash
   ansible-playbook kubernetes_sigs.kubespray.remove_node -i inventory/hawkfield.nodes.yml \
     --become --forks 1 -e node=<old> -e skip_confirmation=true \
     -e '{"ansible_user": "<you>", "ignore_assert_errors": true}'
   ```
   This removes the etcd member and **wipes Kubernetes and etcd from the old VM**, so it cannot
   rejoin. It is no longer a quick way back.

   kubeadm points a joined node's admin kubeconfig at the first control plane. `kubernetes-nodes.yml`
   changes that to the node's own API server, because otherwise `kubectl` on the new nodes breaks when
   the first node is removed. If the last step, `Delete node`, still fails to connect, check that the
   etcd member is gone and `server` in `/etc/kubernetes/admin.conf` is `https://127.0.0.1:6443`, then
   run `kubectl delete node <old>`.
3. Take the old node out of the inventory and rerun, so etcd and the API servers list only current
   members. The new node's API server does not list itself until this is done:
   ```bash
   ansible-playbook kubernetes-nodes.yml -i inventory/hawkfield.nodes.yml --become --forks 1 \
     -e '{"ansible_user": "<you>", "ansible_ssh_pass": null, "upgrade_cluster_setup": true}'
   ```
   Check Plex and Factorio again first, and that the grace period is still raised on every node.
4. If the old node was first, set `server` in the `cluster-info` ConfigMap in `kube-public` to a
   current node.
5. Run `fstrim /` on the old VM, then on its host:
   ```bash
   qm set <old vmid> --onboot 0 --tags retired
   qm shutdown <old vmid>
   ```
   Stopped VMs stay in the Proxmox inventory, so with the old tags the hourly base run would fail.

## Check

Use the checks in [kubernetes-upgrade.md](kubernetes-upgrade.md#check), and also:

- `--etcd-servers` in `/etc/kubernetes/manifests/kube-apiserver.yaml` lists the current three on
  every node.
- `server` in the `kube-proxy` ConfigMap is `https://127.0.0.1:6443`, not a node's address.
- No node has the `node.kubernetes.io/exclude-from-external-load-balancers` label.
- `etcd_backup_last_success_timestamp_seconds` and
  `kubernetes_certificate_expiry_timestamp_seconds` exist for the new node.

Plex's session count comes from an exporter that polls every 15 minutes, and it can disappear after a
network fault. Restart the `media-exporter` pod to refresh it.

## Hand the VM to Terraform

In `terraform/hawkfield-kubernetes/main.tf`, add the node to `local.nodes` and import it:

```hcl
import {
  to = proxmox_vm_qemu.node["<new>"]
  id = "<host>/qemu/<vmid>"
}
```

The plan on the PR must say 0 to add, **0 to change** and 0 to destroy. Any change makes Terraform
resend settings such as `bios`. If one is not already in the VM's config, Proxmox leaves it pending
until a reboot. `ignore_changes` lists the attributes that always differ after an import, so Terraform
does not manage those on these nodes.

k8s-hawk-4 and k8s-hawk-5 were built without `bios` set. The first real Terraform change to either one
should therefore fail and ask for a reboot. Before making one, drain the node, run
`qm set <vmid> --bios seabios` and reboot it.

Delete the import block once it has been applied.

## Afterwards

Update everything else that names the old node: the watchdog monitors, the version-check script, the
README and the hardware docs.

The kubeconfig in RustFS (`hawkfield.conf`) also needs refreshing after every swap. Its client
certificate expires on **2027-04-05**, earlier than the cluster's own certificates, so replace it before
then.
`kubernetes.yml` uploads it from whichever node its upload task picks, so check which address it has.
