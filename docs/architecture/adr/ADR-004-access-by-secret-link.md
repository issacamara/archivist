# ADR-004: Access by revocable secret link

## Identity and status

- ID: ADR-004-access-by-secret-link
- Owner: sf-architect-agent (author); decision: repository owner at the architecture gate
- Status: Proposed (approval is recorded on the architecture PR, not in this file)
- Related: [SAD](../sad-archivist.md), BRD PR #2, UX PR #3, BR-008, BR-015, RK-A, UX-001

## Context

Approved inputs: BRD head `2279e1a76d9865d63e6d0b399831ed41c72191be`, UX head `23941092783f85e1b4f32ed6db7dcdf6f9842b73`, target gcp with Terraform.

The owner chose a private link with no sign-in (BR-015). That conflicts with single-user use and the no-colleague rule (BR-008): anyone with the link can read and change saved entries (RK-A). The business decision deferred RK-A to this gate. The UX has no sign-in screen (UX-001).

## Decision (proposed default; the owner decides at the gate)

- The link is `https://<service>/#k=<key>` with a 256-bit random key stored in Secret Manager. The fragment is not sent to the server or logged. The UI posts it once to `/api/session`, receives an `HttpOnly; Secure; SameSite=Strict` cookie, and clears the fragment.
- Every `/api/*` route except `/api/session` checks the cookie in constant time. Static UI files contain no data and are public.
- Rotation: add a secret version, disable the old one, roll a revision; old links stop working.
- Exposure limits: daily ask cap, max 1 instance, no export.

## Alternatives and consequences

- Identity-Aware Proxy limited to the owner's Google account: removes the link exposure and the cost risk, at the cost of a Google sign-in, which the owner declined in BR-015. Terraform change only (IAP on Cloud Run, invoker removed from `allUsers`); the app code is unaffected. Recommended if the owner wants RK-A closed.
- Plain unlisted URL with no key: no revocation, anyone discovering the service URL has access. Rejected.
- Consequences of the default: possession of the link or cookie is full access; a leaked link is fixed by rotation, not prevented. `allUsers` invoker is required, which an organisation policy (domain restricted sharing) could block; the owner's projects are assumed to have no such policy.

## Verification and approval

Verified as listed in the SAD test strategy. Applicable decision: the human architecture decision on the architecture PR head.
