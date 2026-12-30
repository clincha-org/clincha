# Runbook: Kubernetes upkeep alerts

These cover slow problems on the Hawkfield nodes. None of them means something is down.

Certificate expiry and pending reboots come from `kubernetes-metrics.timer`, which runs hourly on
each node and is installed by `Ansible/kubernetes-metrics.yml`. Being behind on Kubernetes itself is
not an alert: the weekly `kubernetes-versions.yaml` workflow opens an issue instead.

## KubernetesCertificateExpiring

A control-plane or kubelet certificate has under 60 days left. They last a year and every
[upgrade](kubernetes-upgrade.md) renews the control-plane ones, so upgrading is the best fix. To
renew them without upgrading, on one node at a time:

```bash
sudo /usr/local/bin/kubeadm certs check-expiration
sudo /usr/local/bin/kubeadm certs renew all
```

The API server, controller manager and scheduler keep the old certificates until they restart.

`kubelet-client` is different: kubelet renews it by itself, so an alert for it means that has stopped
working. Check `journalctl -u kubelet`.

If `ca.crt` or `front-proxy-ca.crt` is listed, stop. Replacing a cluster's CA is a separate and much
larger job.

## KubernetesVersionsMixed

An upgrade stopped partway. Find the node that is behind, then rerun the
[upgrade](kubernetes-upgrade.md), which goes through every node again:

```bash
kubectl get nodes
```

## KubernetesNodeRebootOverdue

An update, usually a kernel, has waited over 14 days for a reboot. Run the **Kubernetes node reboot**
workflow, first with `dry_run` on and then with it off. It drains and reboots, one at a time, only the
nodes that need it, and stops if a health check fails. Check nobody is playing Factorio first: it checks
Plex but not Factorio.

By hand, for one node at a time, with the others `Ready` and etcd healthy:

```bash
kubectl drain <node> --ignore-daemonsets --delete-emptydir-data
ssh <node> sudo reboot
kubectl uncordon <node>
```

## KubernetesNodeMetricsStale

The node was rebuilt without the exporter, or it stopped working. While this fires, the certificate
and reboot alerts cannot see that node.

```bash
ssh <node> systemctl status kubernetes-metrics.timer kubernetes-metrics.service
```

If the units are missing, run `Ansible/kubernetes-metrics.yml`.
