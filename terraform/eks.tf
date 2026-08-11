module "eks" {
  source  = "terraform-aws-modules/eks/aws"
  version = "~> 20.31"

  cluster_name    = local.name
  cluster_version = var.cluster_version

  vpc_id     = module.vpc.vpc_id
  subnet_ids = module.vpc.private_subnets

  # Public endpoint keeps the demo reachable from GitHub-hosted runners.
  # For a private cluster, run the deploy job on a self-hosted runner in-VPC.
  cluster_endpoint_public_access = true

  # Grants the identity running `terraform apply` cluster-admin, otherwise
  # you apply the cluster and then cannot talk to it.
  enable_cluster_creator_admin_permissions = true

  cluster_addons = {
    coredns                = {}
    eks-pod-identity-agent = {}
    kube-proxy             = {}
    vpc-cni                = { before_compute = true }
  }

  eks_managed_node_groups = {
    default = {
      instance_types = var.node_instance_types
      desired_size   = var.node_desired_size
      min_size       = var.node_min_size
      max_size       = var.node_max_size
      capacity_type  = "ON_DEMAND"

      labels = {
        workload = "general"
      }
    }
  }
}
