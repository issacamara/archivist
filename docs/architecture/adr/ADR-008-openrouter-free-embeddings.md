# ADR-008: Embeddings through OpenRouter free models

## Identity and status

- ID: ADR-008-openrouter-free-embeddings
- Owner: sf-architect-agent (author); decision: repository owner at the architecture gate
- Status: Proposed (needs the human architecture decision on the PR head)
- Amends: the embeddings clause of [ADR-007](ADR-007-free-gemini-api-primary-and-fallback.md); generation clauses of ADR-007 stand
- Related: [SAD](../sad-archivist.md), issue #55, ADR-002, BR-002, BR-011, BR-012, T13

## Context

The first dev ingest (issue #24) failed at embedding. The Gemini key first used returned 402 Payment Required, a replacement key returned 429 (quota), so no index exists and `/health` answers 503. ADR-007 assumed the free Gemini tier covers `gemini-embedding-001`; that did not hold for the owner's keys.

The owner prefers a free OpenRouter embedding model. Probe on 2026-12-05 with the owner's key (output: HTTP status, vector count and length only):

| Model | Result | Native length | With `dimensions: 768` |
| --- | --- | --- | --- |
| `nvidia/nemotron-3.5-embed-1b:free` | 200 | 2048 | 200, 768 |
| `nvidia/nemotron-3.5-embed-8b:free` | 200 | 4096 | 200, 768 |
| `nvidia/nemotron-3-embed-1b:free` | 410 end of life 2026-11-23 | n/a | n/a |

The OpenRouter embeddings API is `POST https://openrouter.ai/api/v1/embeddings` with `model`, `input` (string or array), optional `dimensions`, `encoding_format`; it has no query/document task parameter. The code keeps `EMBEDDING_DIMS = 768`, so the index and runtime contract (ADR-002, `archivist.index`) need no change. Free endpoints are rate limited (numbers not published on the model page) and the free NVIDIA endpoint logs inputs to improve NVIDIA products and says not to send confidential or personal data.

## Decision

- Embeddings (index and queries) come from one OpenRouter free model, `nvidia/nemotron-3.5-embed-1b:free` by default (`embedding_model_id`; the 8B model is a configuration alternative), requested with `dimensions: 768`. Vectors are L2-normalised as today. One model for index and queries stays the rule; the manifest still records model and dims, and the app still refuses an index whose model differs.
- Generation is unchanged: Gemini primary and fallback (ADR-007).
- New Terraform variable `embedding_backend` (`gemini_api` default, `openrouter`), exported as `EMBEDDING_BACKEND` to the service and the ingest job, validated like `model_backend`. A secret container `openrouter-api-key` (no value in state, the owner adds the version, same as `gemini-api-key`); `OPENROUTER_API_KEY` is injected only when the secret is ready and the backend is `openrouter`.
- New embedding-only transport in `archivist.models` that calls the endpoint above, translates HTTP 429 to the existing `rate`/`quota` failures, 5xx and timeouts to `server`/`timeout`, 402/403 to a non-retryable `Rejected`, and never logs inputs, outputs or the key. Same `Busy` handling and ingest pause/resume as today.
- With no query/document parameter the same text format is embedded for passages and questions. Retrieval quality on a few known questions is checked after the first ingest (issue #24 evidence) before the index is relied on.

## Data use and risk

- Under the free endpoint terms the book text (ingest) and every asked question (queries) are sent to NVIDIA via OpenRouter and logged to improve NVIDIA products. This is a different position from ADR-007, where Google's EEA terms say content is not used to improve its products. The owner accepts this for personal single-user use of their own copy, with the A2 statement (BR-012) unchanged; this is the owner's decision, not a legal conclusion. If the owner will not accept it, use a paid OpenRouter embedding model (same code, a different `embedding_model_id`, one re-ingest) or the paid Gemini path.
- Availability: the free model has a single provider and may be withdrawn (the previous free model ended on 2026-11-23). On withdrawal embeddings fail closed (`busy`, existing index keeps serving). Changing models needs one re-ingest because vectors from different models are not comparable.
- Rate limits unknown: ingest keeps its bounded Busy wait; if limits prove too small, switch the model id to a paid model (cents for this book).

## Alternatives and consequences

- Paid Gemini API key (ADR-007 upgrade path 1): same models and no code change, small cost; not chosen.
- Paid cheap OpenRouter model (for example a BGE or Voyage model, well under a cent for this book): same transport as this decision, one variable apart; the fallback if the free model is withdrawn or logs are unacceptable.
- Vertex AI (issue #40): compliant and billed through GCP, but a larger change; stays open.
- Consequences: no embedding spend; new third-party data flow; two providers to keep available; dependency on a free model that may disappear.

## Verification and approval

Verification at implementation: unit tests for the transport (200, 429, 5xx, 402, malformed, timeout, no logging of inputs or key), config validation for `embedding_backend`, an ingest and `/health` check on dev with the manifest showing the OpenRouter model and 768 dims, and a retrieval check of known questions. Applicable decision: the human architecture decision on this PR head.
