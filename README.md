# clincha

This is my personal cloud. Two sites — Hawkfield (Bristol) and London — running physical servers that I built myself. The full stack goes Proxmox → Packer → Terraform → Ansible → Kubernetes → Flux CD. It's more than a home lab but probably less than a cloud. I want to be the ultimate full stack developer, not just understanding the code that runs but the complete environment it runs in, right down to the electrons leaving the plug.

<p align="center">
  <a href="https://www.ui.com"><img src="https://img.shields.io/badge/UniFi-0559C9?style=for-the-badge&logo=ubiquiti&logoColor=white" alt="UniFi"></a>
  <a href="https://tailscale.com"><img src="https://img.shields.io/badge/Tailscale-242424?style=for-the-badge&logo=tailscale&logoColor=white" alt="Tailscale"></a>
  <a href="https://www.proxmox.com"><img src="https://img.shields.io/badge/Proxmox-E57000?style=for-the-badge&logo=proxmox&logoColor=white" alt="Proxmox"></a>
  <a href="https://www.packer.io"><img src="https://img.shields.io/badge/Packer-02A8EF?style=for-the-badge&logo=packer&logoColor=white" alt="Packer"></a>
  <a href="https://www.terraform.io"><img src="https://img.shields.io/badge/Terraform-7B42BC?style=for-the-badge&logo=terraform&logoColor=white" alt="Terraform"></a>
  <a href="https://www.ansible.com"><img src="https://img.shields.io/badge/Ansible-EE0000?style=for-the-badge&logo=ansible&logoColor=white" alt="Ansible"></a>
  <a href="https://kubernetes.io"><img src="https://img.shields.io/badge/Kubernetes-326CE5?style=for-the-badge&logo=kubernetes&logoColor=white" alt="Kubernetes"></a>
  <a href="https://fluxcd.io"><img src="https://img.shields.io/badge/Flux_CD-5468FF?style=for-the-badge&logo=flux&logoColor=white" alt="Flux CD"></a>
</p>

## Infrastructure

```mermaid
graph LR
    subgraph "Hawkfield (Bristol)"
        direction TB
        udm_h[UDM Pro] --> hawk01[hawk01]
        udm_h --> hawk02[hawk02]
        udm_h --> hawk03[hawk03]
        hawk01 --> kh4[k8s-hawk-4]
        hawk02 --> kh5[k8s-hawk-5]
        hawk03 --> kh6[k8s-hawk-6]
        hawk02 --> claude[claude-hawk-1]
    end

    udm_h -. Tailscale .- udm_l

    subgraph "London"
        direction TB
        udm_l[UDM Pro] --> lon01[lon01]
        lon01 --> kl1[k8s-lon-1]
    end
```

Everything is deployed as code: Packer builds VM templates, Terraform provisions them, Ansible configures them, and Flux CD continuously reconciles Kubernetes workloads from this repo.

### Site Details

| | Hawkfield (Bristol) | London |
|---|---|---|
| **Proxmox hosts** | hawk01, hawk02, hawk03 | lon01 |
| **K8s nodes** | 3x 10-core, 32GB (10.1.2.104–106) | 1x 4-core, 8GB (10.2.2.101), not running Kubernetes |
| **Ingress** | ingress-nginx, Traefik | — |
| **Infrastructure** | MetalLB, cert-manager | — |
| **Monitoring** | Prometheus, Grafana, Uptime Kuma | — |
| **Applications** | Homepage, Factorio, Anchor, Giftlist, Learn, Kindle Wonder | — |
| **Other VMs** | claude-hawk-1 (Claude Code) | — |

Per-machine hardware spec sheets — board, CPU, memory, drives, free slots and upgrade paths — are in [Documentation/hardware](Documentation/hardware/README.md).

How Kubernetes is built, upgraded and restored is in [Documentation/kubernetes](Documentation/kubernetes/README.md).

What the NAS backs up, what it deliberately does not, and why — [Documentation/hawkstore/backup-policy.md](Documentation/hawkstore/backup-policy.md).

What each app on the NAS is for, and what has been removed — [Documentation/hawkstore/apps.md](Documentation/hawkstore/apps.md).

How the NAS web UI gets a real Let's Encrypt certificate, and how to rotate its Cloudflare token — [Documentation/hawkstore/tls-certificate.md](Documentation/hawkstore/tls-certificate.md).

## Workflow Status

### Infrastructure

[![Packer Build](https://github.com/clincha-org/clincha/actions/workflows/packer.yaml/badge.svg)](https://github.com/clincha-org/clincha/actions/workflows/packer.yaml)
[![Terraform Apply](https://github.com/clincha-org/clincha/actions/workflows/terraform.yaml/badge.svg)](https://github.com/clincha-org/clincha/actions/workflows/terraform.yaml)
[![Terraform Plan (PR)](https://github.com/clincha-org/clincha/actions/workflows/terraform-plan.yaml/badge.svg)](https://github.com/clincha-org/clincha/actions/workflows/terraform-plan.yaml)
[![Ansible Base Configuration](https://github.com/clincha-org/clincha/actions/workflows/ansible-base.yaml/badge.svg)](https://github.com/clincha-org/clincha/actions/workflows/ansible-base.yaml)

### Maintenance

[![Ansible Update Proxmox](https://github.com/clincha-org/clincha/actions/workflows/ansible-update-proxmox.yaml/badge.svg)](https://github.com/clincha-org/clincha/actions/workflows/ansible-update-proxmox.yaml)

### CI/CD

[![Ansible Lint](https://github.com/clincha-org/clincha/actions/workflows/ansible-lint.yaml/badge.svg)](https://github.com/clincha-org/clincha/actions/workflows/ansible-lint.yaml)

## The Journey

From rack-mounting servers with a friend in London, to negotiating noise levels with my parents in Bristol, to finally getting Kubernetes clusters humming across both sites — the path here has been anything but straight. Read the full story in [Documentation/journey.md](Documentation/journey.md).
