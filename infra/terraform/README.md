# AWS infrastructure

This root module provisions the staging/production baseline:

- VPC with public ALB subnets and private API/worker/data subnets
- RDS Postgres with 7-day PITR, encryption, and production deletion protection
- ElastiCache Redis
- Versioned, encrypted, private S3 bucket for assets
- ECR repository with scan-on-push and a 30-image lifecycle
- ECS Fargate API and worker services with circuit-breaker rollback
- ALB with `/readyz` health checks, optional HTTPS
- CloudWatch logs and storage/CPU/5xx alarms
- Secrets Manager for application and provider credentials

## Apply

```bash
export TF_VAR_public_app_url="https://app.example.com"
export TF_VAR_public_api_url="https://api.example.com"
export TF_VAR_container_image="<ecr-repo>:<sha>"
terraform -chdir=infra/terraform init
terraform -chdir=infra/terraform plan -out=tfplan
terraform -chdir=infra/terraform apply tfplan
```

Configure the S3/DynamoDB backend in `versions.tf` before the first shared
apply. Use separate state files and AWS accounts for staging and production.

## Secrets

Provider keys, the database URL, `SECRET_KEY`, and the Fernet `ENCRYPTION_KEY`
are generated or supplied through Terraform and stored in Secrets Manager. Do
not commit `terraform.tfvars`; pass values through CI environment variables or
`TF_VAR_*`.

## Release migrations

Migrations are run by `.github/workflows/release.yml` as an ECS task before the
API and worker services are updated. The application never runs
`alembic upgrade` on startup outside SQLite development.

## Restore

Point-in-time restore:

```bash
aws rds restore-db-instance-to-point-in-time \
  --source-db-instance-identifier authograph-production-db \
  --target-db-instance-identifier authograph-production-db-restore \
  --restore-time <ISO-8601> \
  --db-instance-class db.r6g.large \
  --no-publicly-accessible
```

S3 version restore is documented in `docs/dr.md`. Run both drills before launch.

## Verification in CI

CI formats and validates this configuration without applying it. Applying and
destroying infrastructure is a manual, reviewed operation.
