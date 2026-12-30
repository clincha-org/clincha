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
4. Check the [component versions](../kubernetes/versions.md) support the new Kubernetes.
5. On every node, check the disk is under 65% full: `df -h /`.
6. Merge the PR. That is the approval; the workflow asks for no other.

## Run

Run the **Kubernetes upgrade** workflow. Leave `dry_run` on first: it runs only the checks. Then run it
again with `dry_run` off.

It stops before changing anything unless all of these are true:

- every node is `Ready` and none is cordoned
- etcd has all its members
- every pod is ready and Flux is reconciled
- no alert is firing, apart from those in `kubernetes_health_ignored_alerts`
- nobody is watching Plex. That count can be 15 minutes old. Factorio is **not** checked
- the upgrade does not skip a minor version

It then takes an etcd snapshot from each node, restarts etcd one member at a time, and upgrades one
node at a time. The same health checks run after each node, before it takes pods again. If one fails,
the upgrade stops there with that node cordoned.

To run it by hand instead, use a virtualenv with `requirements-kubespray.txt`, from `Ansible/`. No vault
password is needed:

```bash
ansible-playbook kubernetes-upgrade.yml -i inventory/hawkfield.nodes.yml --become \
  -e '{"ansible_user": "<you>", "ansible_ssh_pass": null}'
```

Add `"upgrade_node_confirm": true` to that JSON to pause before each node. It must be JSON:
`-e upgrade_node_confirm=true` passes a string, and the play fails after etcd has already been upgraded.

Use that inventory, not `hawkfield.proxmox.yml`. Rerunning the same command is
safe, but it drains every node again.

## Check

```bash
kubectl get nodes -o wide
kubectl get pods -A | grep -vE 'Running|Completed'
kubectl get kustomizations,helmreleases -A | grep -v True
kubectl get cm kube-proxy -n kube-system -o yaml | grep '^    mode:'   # must be nftables
kubectl get --raw /api/v1/nodes/<node>/proxy/configz | jq '.kubeletconfig | with_entries(select(.key | test("^image")))'
```

Also open an app through its hostname, and run `etcd-backup` again on each node. Then update
[versions.md](../kubernetes/versions.md) and start the next minor.

## If it goes wrong

- **The workflow stopped after a node.** Fix what the failed check names, `kubectl uncordon` the node,
  and run the workflow again. It drains every node again, including the finished ones.
- **A node hits `DiskPressure`.** Draining the last node packs its pods onto the others, and their
  images come with them. Remove `/tmp/releases`, wait for the condition to clear, then delete the
  leftover `Evicted` pods. See [disk-space.md](disk-space.md).
- **An app is slow to return.** Usually an image pull, which kubelet does one at a time. Look at
  the pod's events before stepping in.
- **A node does not return, or etcd loses a member.** Stop. Two members still have quorum; do not
  touch another node.
