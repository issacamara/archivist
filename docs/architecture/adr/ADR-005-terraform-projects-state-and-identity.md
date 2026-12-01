# ADR-005: Terraform projects, state and identity

## Identity and status

- ID: ADR-005-terraform-projects-state-and-identity
- Owner: sf-architect-agent (author); decision: repository owner at the architecture gate
- Status: Proposed (approval is recorded on the architecture PR, not in this file)
- Related: [SAD](../sad-archivist.md), BRD PR #2, UX PR #3, AGENTS.md (Terraform mandatory)

## Context

Approved inputs: BRD head `2279e1a76d9865d63e6d0b399831ed41c72191be`, UX head `23941092783f85e1b4f32ed6db7dcdf6f9842b73`, target gcp with Terraform.

Both environments are on GCP and Terraform is mandatory, with defined state, locking, access, credentials, review, apply, verification and recovery. CI is GitHub Actions. The repository is private on a free plan, so GitHub gates are advisory.

## Decision

- Two GCP projects, `archivist-dev-<suffix>` and `archivist-prod-<suffix>`, created and billed by the owner.
- `infra/bootstrap` (applied by the owner once per project) creates the state bucket (versioned, private), the GitHub OIDC Workload Identity provider bound to this repository, and two service accounts: `deployer` (bound to the env branch ref: `development` or `main`) and `planner` (read-only, any ref of this repo).
- `infra/app` (applied by CI after a human-approved merge) holds all workload resources, same code for both envs, differing only in tfvars and backend config.
- GCS backend with native locking; object versioning for state recovery. No service account keys; no secret values in state.
- Plan on every infra PR (planner, `-lock=false`), posted for review; apply from the saved plan after merge with a guard that fails on destroying Firestore, the corpus bucket or the state bucket.

## Alternatives and consequences

- One project with name prefixes: weaker isolation of IAM, data and spend. Rejected.
- Service account JSON keys in GitHub secrets: long-lived credential. Rejected.
- Terraform Cloud or a separate state project: extra account or project for one user. Rejected.
- Consequences: the deployer SA needs broad rights in its own project to run Terraform (IAM admin, service usage); the WIF ref condition and the human merge gate are the controls. Bootstrap is a manual owner step and its drift is checked by re-running its plan.

## Verification and approval

Verified as listed in the SAD test strategy. Applicable decision: the human architecture decision on the architecture PR head.
