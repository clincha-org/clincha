locals {
  nodes = {
    k8s-hawk-4 = { host = "hawk01", vmid = 117, ip = "10.1.2.104", disk = "50G" }
    k8s-hawk-5 = { host = "hawk02", vmid = 115, ip = "10.1.2.105", disk = "80G" }
    k8s-hawk-6 = { host = "hawk03", vmid = 116, ip = "10.1.2.106", disk = "50G" }
  }
}

# Not the ubuntu-server module: importing into it needs an update, which would reboot these nodes.
resource "proxmox_vm_qemu" "node" {
  for_each = local.nodes

  name         = each.key
  target_nodes = [each.value.host]
  vmid         = each.value.vmid
  clone        = "ubuntu2404"

  cpu {
    cores   = 10
    sockets = 1
    type    = "host"
  }

  memory = 32768
  agent  = 1
  scsihw = "virtio-scsi-single"
  tags   = "base,kubernetes,kubernetes_master,kubernetes_worker"

  network {
    id     = 0
    bridge = "vmbr1"
    model  = "virtio"
    mtu    = 1 # Inherit from bridge
    queues = 10
  }

  ipconfig0              = "ip=${each.value.ip}/24,gw=10.1.2.1"
  start_at_node_boot     = true
  power_state            = "running"
  automatic_reboot       = false
  define_connection_info = false

  startup_shutdown {
    order            = -1
    shutdown_timeout = -1
    startup_delay    = -1
  }

  disks {
    ide {
      ide2 {
        cloudinit {
          storage = "local-lvm"
        }
      }
    }
    virtio {
      virtio0 {
        disk {
          storage   = "local-lvm"
          size      = each.value.disk
          format    = "raw"
          discard   = true
          iothread  = true
          replicate = true
        }
      }
    }
  }

  # These differ after an import, and any difference sends an update to the VM.
  lifecycle {
    ignore_changes = [
      additional_wait,
      agent_timeout,
      automatic_reboot,
      automatic_reboot_severity,
      ciupgrade,
      clone,
      clone_wait,
      description,
      full_clone,
      power_state,
      skip_ipv4,
      skip_ipv6,
      vm_state,
    ]
  }
}

# Delete this once applied: planning a cluster rebuild fails while it is here.
import {
  to = proxmox_vm_qemu.node["k8s-hawk-6"]
  id = "hawk03/qemu/116"
}
