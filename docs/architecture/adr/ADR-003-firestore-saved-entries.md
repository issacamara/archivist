# ADR-003: Firestore for saved entries

## Identity and status

- ID: ADR-003-firestore-saved-entries
- Owner: sf-architect-agent (author); decision: repository owner at the architecture gate
- Status: Proposed (approval is recorded on the architecture PR, not in this file)
- Related: [SAD](../sad-archivist.md), BRD PR #2, UX PR #3, BR-006, UX-015 to UX-018

## Context

Approved inputs: BRD head `2279e1a76d9865d63e6d0b399831ed41c72191be`, UX head `23941092783f85e1b4f32ed6db7dcdf6f9842b73`, target gcp with Terraform.

Saved entries hold question, answer and citation only, under 200 after a year, kept until the owner deletes, editable, hard delete, no undo or expiry (BR-006, UX-016 to UX-018). Citation is read-only (UX decision).

## Decision

Firestore Native mode, one `entries` collection, documents `{question, answer, citation: [{chapter, section, page, chunk_ids}], created_at, updated_at, schema_version}`. List ordered by `created_at` descending. Delete is a document delete. No TTL policy. Delete protection on the database; point-in-time recovery on in production (owner decision Q3).

## Alternatives and consequences

- Cloud SQL: always-on cost and migrations for one small table. Rejected.
- A JSON object in GCS: cheapest, but read-modify-write without transactions and awkward edits. Rejected.
- Consequences: serverless, inside the free tier at this volume; emulator available for integration tests; PITR keeps deleted data recoverable by the project owner for 7 days unless disabled.

## Verification and approval

Verified as listed in the SAD test strategy. Applicable decision: the human architecture decision on the architecture PR head.
