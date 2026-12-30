# Merging applies every node here at once, so none may reboot itself.
module "k8s-hawk-4" {
  source           = "../modules/ubuntu-server"
  name             = "k8s-hawk-4"
  target_node      = "hawk01"
  vmid             = 117
  ip_address       = "10.1.2.104"
  memory           = 32768
  boot_disk_size   = "50G"
  data_disk_size   = null
  automatic_reboot = false
  tags             = "base,kubernetes,kubernetes_master,kubernetes_worker"
}

module "k8s-hawk-5" {
  source           = "../modules/ubuntu-server"
  name             = "k8s-hawk-5"
  target_node      = "hawk02"
  vmid             = 115
  ip_address       = "10.1.2.105"
  memory           = 32768
  boot_disk_size   = "80G"
  data_disk_size   = null
  automatic_reboot = false
  tags             = "base,kubernetes,kubernetes_master,kubernetes_worker"
}

# Delete these once applied: planning fails if an imported VM no longer exists.
import {
  to = module.k8s-hawk-4.proxmox_vm_qemu.ubuntu_server
  id = "hawk01/qemu/117"
}

import {
  to = module.k8s-hawk-5.proxmox_vm_qemu.ubuntu_server
  id = "hawk02/qemu/115"
}
