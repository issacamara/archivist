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

## App infrastructure (infra/app)

`infra/app` holds the workload resources for one environment (same code for dev and prod): project services, Artifact Registry, corpus bucket, Firestore, the `gemini-api-key` and `iap-oauth-client-secret` secret containers, runtime and ingest service accounts, the Cloud Run service with native IAP (`iap_enabled`, max 1 instance, concurrency 8), the IAP bindings, and the `archivist-ingest` job. CI applies it; agents never do (ADR-005). Select the environment with `-backend-config=env/<env>.backend.hcl` and `-var-file=env/<env>.tfvars` (copy the `.tfvars.example`; real tfvars stay out of Git).

Owner steps, in order:
1. Apply `infra/bootstrap` (it enables `cloudresourcemanager.googleapis.com`; if you plan before bootstrap finished, enable that API yourself first, Terraform needs it to read the project). Prod bootstrap must exist before the dev apply if you set `prod_deployer_email`.
2. First apply with `secrets_ready = false` (the default) and the placeholder image: this creates the secret containers, but the service and job carry no secret references and no IAP settings yet.
3. Add a version to `gemini-api-key`; create the OAuth consent screen and IAP OAuth client and add its secret as a version of `iap-oauth-client-secret`.
4. Set `iap_oauth_client_id` and `secrets_ready = true` and apply again. Skipping step 3 and flipping the flag fails the plan because the secret version is missing.

Other settings: `owner_email` (required); for dev set `prod_deployer_email` (`deployer@<prod project>.iam.gserviceaccount.com`) so the prod deployer can read the dev repository. If a first apply fails midway, fix the cause and re-run it; Terraform resumes from state.

Notes: the startup probe is TCP, with no HTTP liveness probe, because `/healthz` returns 503 until an index exists (SAD first-deploy exception); readiness of the index is checked by the deploy smoke test. The deployer gets `roles/iam.serviceAccountUser` only on the runtime and ingest accounts. The provider has no write-only argument for the IAP OAuth client secret, so that secret is stored in state (T12, private state bucket). `google-beta` is pinned alongside `google` (both `~> 7.30`) only for `google_project_service_identity`, which is beta-only. Static checks: `terraform fmt -check -recursive infra`, `terraform -chdir=infra/app init -backend=false && terraform -chdir=infra/app validate`, `tflint --chdir infra/app`, `trivy config infra/app`.

## Deploy dev workflow (`.github/workflows/deploy-dev.yml`)

Runs on `push` to `development` (and `workflow_dispatch`, which only does anything on that branch). One job federates to the dev project through Workload Identity as the `deployer` SA (the only job with `id-token: write`) and runs, in order: `terraform plan -out` of `infra/app` with a destroy guard (fails if the plan deletes or replaces the Firestore database or a storage bucket), `terraform apply` of that saved plan, a `plan -detailed-exitcode` drift check (must exit 0), build and push of `sha-<commit>` with the digest captured, `gcloud run deploy --image <repo>@<digest> --no-traffic --tag cand-<short-sha>`, a smoke test of the candidate tag URL through IAP, and only then `update-traffic --to-revisions=<new>=100` plus the same digest on the `archivist-ingest` job. A failing smoke leaves traffic on the previous revision (it is pinned first); a failure while shifting rolls traffic back to it. The job summary and job outputs (`digest`, `revision`, `previous_revision`, `candidate_url`) are the evidence record for the deployment verification issue. Logic is in `scripts/deploy_dev.py`, tested by `tests/test_deploy_dev.py`.

Repository variables (Settings, Secrets and variables, Actions, Variables; same naming as the Terraform plan workflow; none is a secret). If a required one is unset the workflow skips with a warning and applies nothing:

| Variable | Value |
| --- | --- |
| `DEV_GCP_WIF_PROVIDER` | `workload_identity_provider` output of `infra/bootstrap` |
| `DEV_GCP_DEPLOYER_SA` | `deployer_service_account_email` output (this is the deployer, not the planner SA) |
| `DEV_GCP_PROJECT_ID` | dev project ID |
| `DEV_OWNER_EMAIL` | owner Google account (IAP accessor) |
| `DEV_IAP_OAUTH_CLIENT_ID` | IAP OAuth client ID (public); also the ID-token audience of the smoke test |
| `DEV_SECRETS_READY` | `true` after the secret versions exist (staged apply above); until then only `terraform apply` runs and image build, deploy and smoke are skipped with a warning |
| `DEV_TF_EXTRA_VARS` (optional) | JSON object of other non-secret `infra/app` variables, as for the plan workflow |

First deploy: the serving revision still runs the placeholder image, so the smoke test accepts `/healthz` 503 and `/api/ask` `not_ready` (documented SAD exception) and records it as a warning; every later deploy is strict. `/api/ask` `busy` is always a warning. The smoke ID token is issued to the deployer SA by the `google-github-actions/auth` ID-token mode with the OAuth client ID as audience; that mechanism and the IAP access of candidate tag URLs are confirmed only on the first real run (ADR-006). Manual rollback after a shift: `gcloud run services update-traffic archivist --region europe-west1 --to-revisions=<previous revision>=100` (the previous revision is in the job summary). The `dev` GitHub environment is created on first run; add required reviewers there if a manual gate is wanted.
