# Runbook: etcd backups

Covers `EtcdBackupStale` and `EtcdBackupNotReporting` (both warning), and how to restore.

Each Hawkfield control-plane node snapshots its own etcd member every 6 hours to
`userstore/etcd-backup` on hawkstore, in a directory named after the node. The nodes are offset, so
the cluster gets a snapshot every 2 hours, and losing one node leaves the others backing up.
Snapshots are kept for 14 days. A node only prunes after a successful backup, and only its own files.

It is a systemd timer, not a CronJob, so it does not depend on the Kubernetes API it protects.
`Ansible/etcd-backup.yml` installs it; `kubernetes.yml` includes that playbook.

**Snapshots contain every cluster Secret in plain text.** The dataset is encrypted, the files are
root-only, and the export is limited to the three node IPs. Copy them nowhere else, and delete any
working copy when you finish.

## The alerts

| Alert | Fires when |
| --- | --- |
| `EtcdBackupStale` | a node's last good snapshot is over 13 hours old, so two runs were missed |
| `EtcdBackupNotReporting` | a control-plane node has reported no backup at all for 7 hours |

```bash
systemctl list-timers etcd-backup.timer
sudo journalctl -u etcd-backup -u mnt-etcd.mount -n 50
sudo systemctl start etcd-backup     # run one now
```

- **Mount fails:** check hawkstore is up and `userstore` is unlocked. The share is only mounted
  while a backup runs, so an empty `/mnt/etcd` is normal.
- **Snapshot fails:** check that node's etcd with `systemctl status etcd`.
- **Not reporting:** the node was probably rebuilt without the job. Run `etcd-backup.yml`.

## Rehearse a restore

This starts a separate, single-member etcd on localhost and leaves the live one alone. It was last
run on 2026-12-29 on k8s-hawk-2, using a snapshot k8s-hawk-3 had taken on schedule. The restored copy
had the same 1,848 keys, 20 namespaces, 98 Secrets and 3 nodes as the live cluster.

Run it as root on any control-plane node:

```bash
umask 077
W=/var/lib/etcd-rehearsal
mkdir -p $W/nas
mount -t nfs -o ro,nfsvers=4.2,soft 10.1.2.10:/mnt/userstore/etcd-backup $W/nas
ls -lt $W/nas/*/
cp $W/nas/<node>/etcd-<timestamp>.db $W/snapshot.db
umount $W/nas

etcdutl snapshot status $W/snapshot.db -w table

# Also checks the snapshot's built-in checksum
etcdutl snapshot restore $W/snapshot.db --data-dir $W/data --name rehearsal \
  --initial-cluster rehearsal=https://127.0.0.1:12380 \
  --initial-cluster-token etcd-rehearsal \
  --initial-advertise-peer-urls https://127.0.0.1:12380

C=/etc/ssl/etcd/ssl; H=$(hostname)
systemd-run --collect --unit=etcd-rehearsal /usr/local/bin/etcd --name rehearsal --data-dir $W/data \
  --listen-client-urls https://127.0.0.1:12379 --advertise-client-urls https://127.0.0.1:12379 \
  --listen-peer-urls https://127.0.0.1:12380 --initial-advertise-peer-urls https://127.0.0.1:12380 \
  --initial-cluster rehearsal=https://127.0.0.1:12380 --initial-cluster-token etcd-rehearsal \
  --client-cert-auth --trusted-ca-file $C/ca.pem \
  --cert-file $C/member-$H.pem --key-file $C/member-$H-key.pem \
  --peer-client-cert-auth --peer-trusted-ca-file $C/ca.pem \
  --peer-cert-file $C/member-$H.pem --peer-key-file $C/member-$H-key.pem

e() { etcdctl --endpoints=https://127.0.0.1:12379 --cacert=$C/ca.pem \
        --cert=$C/admin-$H.pem --key=$C/admin-$H-key.pem "$@"; }
e endpoint health
e get '' --from-key --keys-only | grep -c .
e get /registry/minions/ --prefix --keys-only
e get /registry/namespaces/ --prefix --keys-only
```

The snapshot status `HASH` is hexadecimal; the backup job logs the same number in decimal.

Clean up:

```bash
systemctl stop etcd-rehearsal
rm -rf /var/lib/etcd-rehearsal
```

## Restore the live cluster

**Only for when etcd has lost quorum for good, or its data is wrong on every member.** If one node is
broken and the other two are healthy, do not restore: replace that member instead.

Rolling back etcd undoes every cluster change since the snapshot. App data on hawkstore is not
affected.

This procedure has **not** been run against the live cluster. The restore command is the one rehearsed
above; the steps around it follow the
[etcd recovery guide](https://etcd.io/docs/v3.5/op-guide/recovery/).

1. Copy **one** snapshot to `/root/restore.db` on all three nodes, as above.
2. On every node, stop the control plane, then etcd:
   ```bash
   mkdir -p /root/manifests && mv /etc/kubernetes/manifests/kube-*.yaml /root/manifests/
   systemctl stop etcd-backup.timer etcd
   mv /var/lib/etcd /var/lib/etcd.before-restore
   ```
3. On every node, restore with that node's own name and address. `--bump-revision` and
   `--mark-compacted` stop controllers trusting cached state from after the snapshot.
   ```bash
   . /etc/etcd.env
   etcdutl snapshot restore /root/restore.db --data-dir /var/lib/etcd --name "$ETCD_NAME" \
     --initial-cluster "$ETCD_INITIAL_CLUSTER" --initial-cluster-token "$ETCD_INITIAL_CLUSTER_TOKEN" \
     --initial-advertise-peer-urls "$ETCD_INITIAL_ADVERTISE_PEER_URLS" \
     --bump-revision 1000000000 --mark-compacted
   chmod 700 /var/lib/etcd
   ```
   Member names do not follow the hostnames: `etcd2` is k8s-hawk-3. `etcd_member_name` in
   `Ansible/inventory/hawkfield.nodes.yml` lists them all.
4. Start etcd on all three within a few seconds of each other: `systemctl start etcd`. It waits for a
   second member before it reports ready. Confirm 3/3 with
   `etcdctl endpoint health --cluster`, using the certificates from `/etc/etcd.env`.
5. Put the control plane back: `mv /root/manifests/kube-*.yaml /etc/kubernetes/manifests/`.
6. Restart kubelet on every node, then check nodes, pods and Flux. Flux reapplies anything merged since
   the snapshot.
7. `systemctl start etcd-backup.timer`, and delete `/root/restore.db`. Delete
   `/var/lib/etcd.before-restore` once you are sure.
