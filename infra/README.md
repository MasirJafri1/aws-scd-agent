# Terraform Infrastructure (Universal Agent Starter Kit)

All project-owned AWS resources (optional private S3 bucket and SSM-managed EC2 host) are defined here. By default `enable_s3 = false` and `enable_ec2 = false` so local validation incurs zero cloud resources or charges.

## Commands (Windows PowerShell)

```powershell
terraform -chdir=infra init
terraform -chdir=infra fmt -check -recursive
terraform -chdir=infra validate
terraform -chdir=infra test
```

## Live Plan / Apply / Destroy (Requires Explicit Approval)

```powershell
terraform -chdir=infra plan -out=demo.tfplan
terraform -chdir=infra show demo.tfplan
# Only after reviewing plan and explicit approval:
terraform -chdir=infra apply demo.tfplan
terraform -chdir=infra output
```

Teardown:
```powershell
terraform -chdir=infra plan -destroy -out=destroy.tfplan
terraform -chdir=infra apply destroy.tfplan
```
