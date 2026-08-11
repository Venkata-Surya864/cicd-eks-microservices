output "cluster_name" {
  description = "EKS cluster name; feed into `aws eks update-kubeconfig`."
  value       = module.eks.cluster_name
}

output "cluster_endpoint" {
  value = module.eks.cluster_endpoint
}

output "region" {
  value = var.region
}

output "ecr_repository_urls" {
  description = "Image push targets, keyed by service."
  value       = { for k, v in aws_ecr_repository.service : k => v.repository_url }
}

output "github_deploy_role_arn" {
  description = "Set this as the AWS_DEPLOY_ROLE_ARN repository variable in GitHub."
  value       = aws_iam_role.github_deploy.arn
}

output "account_id" {
  value = data.aws_caller_identity.current.account_id
}

output "kubeconfig_command" {
  value = "aws eks update-kubeconfig --region ${var.region} --name ${module.eks.cluster_name}"
}
