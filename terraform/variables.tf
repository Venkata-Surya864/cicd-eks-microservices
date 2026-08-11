variable "project" {
  description = "Name prefix applied to all resources."
  type        = string
  default     = "shopdemo"
}

variable "environment" {
  description = "Deployment environment label."
  type        = string
  default     = "prod"
}

variable "region" {
  description = "AWS region."
  type        = string
  default     = "us-east-1"
}

variable "vpc_cidr" {
  description = "CIDR block for the VPC."
  type        = string
  default     = "10.0.0.0/16"
}

variable "cluster_version" {
  description = "Kubernetes version for the EKS control plane."
  type        = string
  default     = "1.31"
}

variable "node_instance_types" {
  description = "Instance types for the managed node group."
  type        = list(string)
  default     = ["t3.medium"]
}

variable "node_desired_size" {
  description = "Desired node count."
  type        = number
  default     = 2
}

variable "node_min_size" {
  type    = number
  default = 2
}

variable "node_max_size" {
  type    = number
  default = 4
}

variable "single_nat_gateway" {
  description = "Use one NAT gateway instead of one per AZ. Cheaper, but a single AZ failure removes egress. Fine for a demo; set false for real prod."
  type        = bool
  default     = true
}

variable "github_repo" {
  description = "GitHub repo allowed to assume the CI deploy role, as 'owner/name'."
  type        = string
  default     = "OWNER/cicd-eks-microservices"
}

variable "services" {
  description = "Service names; one ECR repository is created per entry."
  type        = list(string)
  default     = ["gateway", "catalog", "orders"]
}
