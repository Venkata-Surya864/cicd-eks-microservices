# Copy to terraform.tfvars and edit. terraform.tfvars is gitignored.
project     = "shopdemo"
environment = "prod"
region      = "us-east-1"

# Must match the repository that runs the deploy workflow.
github_repo = "YOUR_GITHUB_USER/cicd-eks-microservices"

# Cost control for a demo cluster.
node_instance_types = ["t3.medium"]
node_desired_size   = 2
node_min_size       = 2
node_max_size       = 4
single_nat_gateway  = true
