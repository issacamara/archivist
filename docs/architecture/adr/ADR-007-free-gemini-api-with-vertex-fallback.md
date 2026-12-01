# ADR-007: Free Gemini API first with Vertex AI fallback

## Identity and status

- ID: ADR-007-free-gemini-api-with-vertex-fallback
- Owner: sf-architect-agent (author); decision: repository owner at the architecture gate
- Status: Accepted by the owner in chat on 2026-12-01 (relayed to the architect; recorded in PR #4). The architecture gate decision on the PR head still applies
- Related: [SAD](../sad-archivist.md), BRD PR #2, UX PR #3, architecture PR #4, BR-002, BR-011, BR-012, ADR-002

## Context

Approved inputs: BRD head `2279e1a76d9865d63e6d0b399831ed41c72191be`, UX head `23941092783f85e1b4f32ed6db7dcdf6f9842b73`, target gcp with Terraform.

The owner chose to use the free Gemini API (Google AI Studio) first for generation and embeddings, falling back to paid Vertex AI on quota, rate-limit or 5xx errors, to keep cost low (BR-011). The owner explicitly accepted that free-tier content (questions and book passages) may be used by Google to improve its products. Retrieval needs query and index embeddings in one vector space (ADR-002), and citations must stay server-built (BR-002).

## Decision

- One SDK (`google-genai`) with two clients: Gemini API (key from Secret Manager `gemini-api-key`) and Vertex AI (runtime service account). Model IDs are Terraform variables: `gemini_api_model_id`, `vertex_model_id`, `embedding_model_id`.
- Fallback triggers: HTTP 429, quota or resource-exhausted errors, 5xx, and timeout (15 s on the Gemini API). No fallback on 4xx validation or safety refusals (those are answered as errors or no-passage). After a quota error the free tier is skipped until its daily reset (in-memory flag; max 1 instance; losing it only costs one failed call); after a rate-limit error it is skipped for 60 s.
- Same response schema and the same server-side citation rule for both providers; `AskResult.provider` records which one answered.
- Embeddings, one vector space: the embedding model must be offered under the same ID by both providers (a Gemini embedding model). An index is embedded entirely by one provider; if the free tier fails mid-ingest, ingest restarts the whole index on Vertex AI rather than mixing. Ingest then embeds 20 sample chunks with both providers; if every pair has cosine similarity of at least 0.999 the manifest records `parity: passed` and query embeddings may fall back across providers. If parity fails or is not run, query embeddings use only the index's provider (if that is the free tier and it fails, the ask returns 502 until the free tier recovers; the owner can re-ingest on Vertex to remove that limit).
- Daily cap: `ask_daily_limit` (default 200) counts asks regardless of provider. Each ask uses one embedding and one generation call (two of each with a clarification), so the free tier's per-day request quota, not the app cap, is normally reached first at heavy use; at a few uses a week neither is reached.
- Key handling: the owner creates the key in AI Studio in a separate project without billing (a billed project is charged at paid rates; checked at bootstrap), restricts it to the Generative Language API, and adds it as a secret version in each environment project. The key is never logged or sent to the browser.

## Alternatives and consequences

- Vertex AI only: simpler, no data use by Google for product improvement, small cost. Not chosen by the owner.
- Gemini API only: no fallback; quota exhaustion would stop the app. Rejected.
- Pin embeddings to Vertex AI only: simplest single vector space; kept as the fallback outcome when parity fails.
- Consequences: free-tier prompts, including licensed book passages, may be kept, read by human reviewers and used by Google; the owner accepted this, and it goes beyond the A2 statement, so copyright and confidentiality risk stays with the owner (no legal conclusion). AC-008 covers app storage only. Free-tier availability may be limited by the owner's location under the Gemini API terms (open question in the SAD); then every call uses Vertex AI. Latency rises by up to 15 s when the free tier fails.

## Verification and approval

Verified as listed in the SAD test strategy. Applicable decision: the human architecture decision on the architecture PR head.
