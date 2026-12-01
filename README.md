# Archivist

Archivist project generated from the software factory template

## Project status

This project starts with factory instructions and GitHub record templates. Its selected deployment target is **gcp** for both development and production. Architecture approval determines the stack, real CI, deployment, verification and rollback.

## Factory source

The factory revision is `a0b00b49b3438a60741c8563c424a0982c2e6a67`. The agents, skills, operating guide and artifact templates are included in this project. Codex subagent roles are registered in `.codex/config.toml`; trust the project in Codex, then ask it to delegate to a named role such as `sf-intake-agent`. Claude Code loads the same instructions through `CLAUDE.md` and offers the roles as subagents from `.claude/agents/`. A revision of UNSET requires regeneration with the actual source commit before setup is complete. Update the included files through a reviewed change when adopting a newer factory revision.

## Project layout

Create real artifacts when needed under docs/intake, docs/requirements, docs/ux, docs/architecture/decisions, docs/architecture/contracts, docs/architecture/diagrams and docs/planning. Add src and tests when implementing the approved stack. Required UML sources use PlantUML .puml files.

The selected deploy guidance is in deploy/gcp/README.md. GitHub issue, PR and workflow guidance is under .github. Linked GitHub records carry approvals, planning and delivery evidence.

## Bootstrap infrastructure (owner apply steps)

`infra/bootstrap` creates, once per GCP project, the Terraform state bucket (`<project>-tfstate`), the GitHub OIDC Workload Identity provider (restricted to `issacamara/archivist`), the `deployer` and `planner` service accounts, the required APIs and the monthly budget alert (5 EUR, alerts at 50, 90 and 100 percent actual and 100 percent forecast). Agents never apply it; the owner does, with their own credentials (ADR-005).

Prerequisites: the project exists with billing linked, and your account can administer the project and the billing account. The budget currency must equal the billing account currency.

```sh
gcloud auth application-default login
cd infra/bootstrap
cp env/dev.tfvars.example env/dev.tfvars   # set billing_account_id; use prod.tfvars.example for prod
terraform init
terraform plan  -var-file=env/dev.tfvars
terraform apply -var-file=env/dev.tfvars
terraform output
```

`env/*.tfvars` is for local use only; keep real values out of Git. Use one working directory (or `-state=<file>`) per environment because the first apply keeps state locally. To move that state into the new bucket afterwards, add `terraform { backend "gcs" { bucket = "<project>-tfstate" prefix = "bootstrap" } }` in a local override file and run `terraform init -migrate-state`.

Outputs for `infra/app` and the workflows: `workload_identity_provider`, `deployer_service_account_email`, `planner_service_account_email`, `state_bucket`. The deployer is not granted `roles/iam.serviceAccountUser` project-wide; `infra/app` grants it on the service accounts it creates.

Static checks: `terraform fmt -check -recursive infra`, `terraform -chdir=infra/bootstrap init -backend=false && terraform -chdir=infra/bootstrap validate`, `tflint --chdir infra/bootstrap`, `trivy config infra/bootstrap`.
