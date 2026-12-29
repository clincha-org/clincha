# The nodes are being replaced one at a time. Until that is done Terraform manages none of them, so
# an apply cannot restart a retired VM. Forgetting a VM does not change it.
removed {
  from = module.k8s-hawk-1

  lifecycle {
    destroy = false
  }
}

removed {
  from = module.k8s-hawk-2

  lifecycle {
    destroy = false
  }
}

removed {
  from = module.k8s-hawk-3

  lifecycle {
    destroy = false
  }
}
