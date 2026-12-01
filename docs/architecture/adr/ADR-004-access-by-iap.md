# ADR-004: Access by Google sign-in through IAP

## Identity and status

- ID: ADR-004-access-by-iap
- Owner: sf-architect-agent (author); decision: repository owner at the architecture gate
- Status: Accepted by the owner in chat on 2026-12-01 (relayed to the architect; recorded in PR #4). The architecture gate decision on the PR head still applies
- Related: [SAD](../sad-archivist.md), BRD PR #2, UX PR #3, architecture PR #4, BR-008, BR-015, RK-A, UX-001

## Context

Approved inputs: BRD head `2279e1a76d9865d63e6d0b399831ed41c72191be`, UX head `23941092783f85e1b4f32ed6db7dcdf6f9842b73`, target gcp with Terraform.

The BRD recorded a private link with no sign-in (BR-015) and flagged the conflict with single-user use (BR-008, RK-A) for this gate. At this gate the owner chose Google sign-in through Identity-Aware Proxy, restricted to their own Google account. The app has no sign-in or account screens (UX-001).

## Decision

- Native IAP on the Cloud Run service (`iap_enabled = true` on `google_cloud_run_v2_service`), no load balancer. It meets the need: one service, one region, Google sign-in, per-user access. A load balancer would add a forwarding rule (roughly 18 USD a month) and more resources for nothing this app needs.
- `roles/iap.httpsResourceAccessor` on the service for `user:${var.owner_email}` (Terraform variable, never hard-coded) and for the environment's CI deployer service account (smoke test). `roles/run.invoker` only for the IAP service agent. No `allUsers` binding.
- The app checks `X-Goog-Authenticated-User-Email` against `ALLOWED_PRINCIPALS` from Terraform and returns 403 otherwise (guard against IAM misconfiguration). The API accepts only JSON and rejects foreign `Origin` headers (CSRF through the IAP session).
- Bootstrap verifies native IAP for the owner's account type. If a custom OAuth client is required (likely for a personal Google account without an organisation), the owner creates the consent screen and client in the console; the client secret is set in IAP settings, never in Terraform state or the repo.

## Alternatives and consequences

- Revocable secret link and cookie (previous proposal): no sign-in, but possession of the link is full access. Rejected by the owner.
- External HTTPS load balancer with serverless NEG and IAP: needed only if native IAP cannot serve the owner's account; over the 5 EUR budget, so it needs an owner decision.
- Consequences: RK-A is closed; only the owner and the CI deployer SA can reach the app. Access now depends on the owner's Google account security. The deployer SA can call the API so the smoke test runs; that is the one non-owner principal.

## Verification and approval

Verified as listed in the SAD test strategy. Applicable decision: the human architecture decision on the architecture PR head.
