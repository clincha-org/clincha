# Runbook: upgrading Kubernetes on Hawkfield

Upgrades run in place with Kubespray, one node at a time. Each node is drained, upgraded and
returned before the next one starts. One minor version takes about 20 to 40 minutes, and most apps
are down for 1 to 5 minutes while they move; a slow image pull can stretch that to 10.

**Never skip a minor version**, of Kubernetes or Kubespray. There is no downgrade: etcd's data
format moves forward only, so the way back is a [snapshot restore](etcd-backup.md).

## Prepare

1. Renovate opens a PR for each new Kubespray minor. Take the lowest one and read its release notes.
2. On that branch, change `version` in `Ansible/galaxy-requirements.yml`, `kube_version` in
   `Ansible/inventory/group_vars/hawkfield.yml`, and `Ansible/requirements-kubespray.txt` to match
   the release's own `requirements.txt`.
3. Check for removed APIs:
   ```bash
   kubectl get --raw /metrics | grep apiserver_requested_deprecated_apis
   ```
4. On every node, check the disk is under 65% full, then take an etcd snapshot:
   ```bash
   df -h /
   sudo rm -rf /tmp/releases     # Kubespray downloads from the last upgrade, about 1 GB
   sudo systemctl start etcd-backup
   ```
5. Check nothing is already broken: all nodes `Ready`, Flux reconciled, only `Watchdog` firing.

## Run

Use a virtualenv with `requirements-kubespray.txt`, from `Ansible/`. No vault password is needed:

```bash
ansible-playbook kubernetes-upgrade.yml -i inventory/hawkfield.nodes.yml --user <you> --become \
  -e '{"upgrade_node_confirm": true}'
```

Use that inventory, not `hawkfield.proxmox.yml`. Kubespray names etcd members by host order, and
Proxmox does not guarantee one.

It restarts etcd on all three nodes first, one at a time, then pauses before each node. Before
answering a pause, check that:

- all nodes are `Ready` and all pods are running
- `sudo etcdctl endpoint health --cluster` reports three healthy members (load `/etc/etcd.env` first)
- nobody is watching Plex. The Tautulli metric can be 15 minutes old

The confirm flag must be JSON as above. `-e upgrade_node_confirm=true` passes a string, and the play
fails after etcd has already been upgraded. Rerunning the same command is safe.

## Check

```bash
kubectl get nodes -o wide
kubectl get pods -A | grep -vE 'Running|Completed'
kubectl get kustomizations,helmreleases -A | grep -v True
kubectl get cm kube-proxy -n kube-system -o yaml | grep '^    mode:'   # must be nftables
kubectl get --raw /api/v1/nodes/<node>/proxy/configz | jq '.kubeletconfig | with_entries(select(.key | test("^image")))'
```

Also open an app through its hostname, and run `etcd-backup` again on each node. Then start the next
minor.

## If it goes wrong

- **A node hits `DiskPressure`.** Draining the last node packs its pods onto the others, and their
  images come with them. Remove `/tmp/releases`, wait for the condition to clear, then delete the
  leftover `Evicted` pods. See [disk-space.md](disk-space.md).
- **An app is slow to return.** Usually an image pull, which kubelet does one at a time. Look at
  the pod's events before stepping in.
- **A node does not return, or etcd loses a member.** Stop. Two members still have quorum; do not
  touch another node.
