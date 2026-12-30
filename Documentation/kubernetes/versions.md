# Component versions

Check this before each Kubernetes upgrade, and update it afterwards. Last checked 2026-12-30, on
Kubernetes 1.36.4.

| Component | Running | Works with Kubernetes | Source |
|---|---|---|---|
| Calico | 3.31.7 | Tested on 1.32 to 1.35. 3.32 is tested on 1.34 to 1.36 | [Calico](https://docs.tigera.io/calico/latest/getting-started/kubernetes/requirements) |
| cert-manager | 1.22.0 | 1.34 to 1.38 | [cert-manager](https://cert-manager.io/docs/releases/) |
| Flux | 2.7.5 | 1.32 to 1.34. 2.10 supports 1.35 to 1.37 | [Flux](https://github.com/fluxcd/flux2/releases) |
| kube-state-metrics | 2.21.0 | Built for 1.37 | [kube-state-metrics](https://github.com/kubernetes/kube-state-metrics#compatibility-matrix) |
| MetalLB | 0.16.2 | 1.13 or later | [MetalLB](https://metallb.io/#requirements) |
| Traefik chart | 43.3.1 | 1.30 or later | [Traefik](https://github.com/traefik/traefik-helm-chart) |

**Known gaps**

- **Calico** runs one version newer than it is tested on. Kubespray 2.32 ships 3.31 with Kubernetes
  1.36, and it has worked since 2026-12-29.
- **ingress-nginx** is retired upstream, so it gets no fixes for newer versions.

## Flux

Flux upgrades itself from the manifest in this repo. Read the release notes for removed APIs, then:

1. Set `flux_version` in `Ansible/group_vars/kubernetes.yml`.
2. Regenerate the manifest with that version of the CLI:
   ```bash
   flux check --pre
   flux install --export --cluster-domain=hawkfield.clinch-home.com \
     > kubernetes/flux/clusters/hawkfield/flux-system/gotk-components.yaml
   ```
3. If the release removes an API version that is still in use, run `flux migrate` first.
4. Merge, then check `flux check` and `flux get all -A`.
