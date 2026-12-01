# ADR-001: Cloud Run single service

## Identity and status

- ID: ADR-001-cloud-run-single-service
- Owner: sf-architect-agent (author); decision: repository owner at the architecture gate
- Status: Proposed (approval is recorded on the architecture PR, not in this file)
- Related: [SAD](../sad-archivist.md), BRD PR #2, UX PR #3, BR-008, BR-011, BR-016

## Context

Approved inputs: BRD head `2279e1a76d9865d63e6d0b399831ed41c72191be`, UX head `23941092783f85e1b4f32ed6db7dcdf6f9842b73`, target gcp with Terraform.

One owner, a few sessions a week, best effort availability (BR-008, BR-016), no spending cap but cost reported (BR-011). The UI is a static page set already prototyped in plain HTML/JS (UX PR #3). The ingest step needs PDF parsing and embeddings; the answer path needs a model client and Firestore.

## Decision

Build one Python 3.12 FastAPI application in one container image. It serves the static UI and the JSON API from the same origin, runs on Cloud Run with min 0 and max 1 instance, and the same image runs the ingest step as a Cloud Run job. The UI stays vanilla HTML/CSS/JS ported from the prototype; no frontend build step.

Python because ingest (pypdf, numpy) and API share one language and one lockfile. Same origin removes CORS and lets a SameSite=Strict cookie protect the API (ADR-004).

## Alternatives and consequences

- Static hosting (GCS/Firebase Hosting) plus a separate API: two deploy targets and CORS for no user benefit. Rejected.
- GKE or a VM: always-on cost and operations for one user. Rejected.
- App Engine standard: workable, but Cloud Run has better Terraform support and the same image runs the job. Rejected.
- TypeScript full stack: viable; Python chosen for the PDF and numeric tooling.
- Consequences: cold starts of a few seconds after idle (inside the 2 minute budget, BR-010); max 1 instance doubles as a spend cap (ADR-004 T1/T9); scaling beyond one user needs only a variable change.

## Verification and approval

Verified as listed in the SAD test strategy. Applicable decision: the human architecture decision on the architecture PR head.
