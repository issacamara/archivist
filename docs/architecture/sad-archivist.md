# SAD: Archivist

## Identity

- Artifact ID: SAD-archivist (version recorded by PR head SHA; this file carries no approval status)
- Owner: sf-architect-agent (author); human architecture gate: repository owner
- Status: Draft for architecture review (the decision lives in the PR decision record)
- Purpose: Implementable design, contracts, risk-based verification and GCP deployment (Terraform) for the approved Archivist BRD and UX specification

## Sources

- Approved BRD `docs/requirements/brd-archivist.md` (BR-001 to BR-016): PR #2, approved head `2279e1a76d9865d63e6d0b399831ed41c72191be`, merge `e252ab1be9bf5791e9cde012a5a8cc9b642f7b8a`. Business decision carries forward RK-A, PDF edition, cost ceiling and TOGAF timing.
- Approved UX `docs/ux/ux-archivist.md` (UX-001 to UX-020), journey and state `.puml` sources and `docs/ux/prototype-archivist.html`: PR #3, approved head `23941092783f85e1b4f32ed6db7dcdf6f9842b73`, merge `ac479d14d9361aee1f0cdeda1becdfaea3beef1b` (this phase's base). The UX decision approved the open questions with their defaults: Trial sheet kept outside the app (UX-019 not applicable), citation read-only, no cancel while loading, no dark-mode requirement beyond the prototype.
- Target: `gcp` for development and production (`.factory.json`), Terraform mandatory. Factory revision `a0b00b49b3438a60741c8563c424a0982c2e6a67`.
- Existing capabilities: `origin/development` holds documents only (no code, CI or Terraform). The factory workflows (`repository-checks`, `issue-labels`, `cleanup-merged-branch`) and `scripts/check_gate.py` arrive with PR #1 (open). The UX prototype is plain HTML/CSS/JS with no dependencies and is reused as the UI starting point.
- Skills used and their revisions: listed in the PR body (factory skills at the factory SHA; installed `google-cicd-terraform`, `cloud-run-basics` and `archify` with content hashes).

## Related records

- Phase PR: recorded in the PR body. Prior phases: PR #2 (business), PR #3 (UX/UI).
- ADRs: [ADR-001](adr/ADR-001-cloud-run-single-service.md), [ADR-002](adr/ADR-002-grounded-answers-in-memory-retrieval.md), [ADR-003](adr/ADR-003-firestore-saved-entries.md), [ADR-004](adr/ADR-004-access-by-secret-link.md), [ADR-005](adr/ADR-005-terraform-projects-state-and-identity.md), [ADR-006](adr/ADR-006-digest-promotion-verify-before-traffic.md).
- Contract: [contracts/openapi.yaml](contracts/openapi.yaml).
- Models: [component](component-archivist.puml), [class](class-archivist.puml), [sequence](sequence-archivist-ask-and-save.puml), [deployment](deployment-archivist.puml). Archify visual (one for this phase) of the deployment model: [deployment-archivist.archify.html](deployment-archivist.archify.html) with its JSON and receipts alongside.

## Approved context and scope

One owner asks study questions and practical scenarios about their own DAMA-DMBOK2 2nd ed. PDF and gets answers grounded only in that book with chapter, section heading and page (BR-001 to BR-007, BR-013). Selected answers are saved, edited and deleted (BR-006). Light use: a few sessions a week, under 200 saved entries after a year, best effort availability (BR-008, BR-016). No sign-in, sharing, export, phone or offline (BR-008, BR-015, UX-001). The acceptance gate is the owner-run trial (BR-010), held outside the app.

Out of scope for this design: multi-source corpora (TOGAF is a later change that repeats the trial, BR-010/AC-018), an in-app trial sheet (UX-019), conversation history, uptime targets (AC-020), multi-user identity.

## Boundaries, stack and contracts

### Components

| Component | Responsibility | Requirements |
| --- | --- | --- |
| Web UI | Static HTML/CSS/vanilla JS ported from the approved prototype: Ask (Study/Scenario, forms), answer panel states, Saved answers (list, inline edit, delete dialog). Renders all model and entry text as text, never HTML. | UX-001 to UX-018, UX-020 |
| API (`archivist.api`) | FastAPI app. Access-key session, request validation, daily ask cap, routes in the contract. Serves the Web UI files. No server-side session state. | BR-006, BR-008, BR-015 |
| Answer service (`archivist.answer`) | Embeds the question, retrieves top passages from the in-memory index, calls Gemini with a per-request response schema, validates citations against retrieved chunk IDs and maps the result to an answer status. | BR-001 to BR-005, BR-007, BR-013 |
| Index (`archivist.index`) | Loads the current index (chunks with chapter, section, page labels and embeddings) from the corpus bucket at startup; cosine top-k in numpy. | BR-002, BR-014 |
| Entries store (`archivist.entries`) | Firestore create, list newest first, update question/answer, hard delete. Citation is immutable after save. | BR-006, UX-015 to UX-018 |
| Ingest job (`archivist.ingest`) | Admin process in the same image, run as a Cloud Run job: reads the PDF, takes chapter and section from the PDF outline and page labels from the PDF, chunks by section, embeds, writes a versioned index and moves the `current` pointer. | BR-002, BR-012, BR-014 |

No other components. Each module is a plain function set; the only interface seam is the model client and entries store, which tests replace with fakes (design-patterns skill: a test fake is the one real pressure; no factory, strategy or repository hierarchy).

### Stack (ADR-001, ADR-002, ADR-003)

- Python 3.12, FastAPI, uvicorn; `google-genai` (Vertex AI mode), `google-cloud-firestore`, `google-cloud-storage`, `pypdf` (BSD), `numpy`. Dependencies locked with `uv` (`uv.lock`, hashes).
- Vertex AI: a GA Gemini Flash-class model for answers and a GA Vertex text-embedding model. Exact model IDs are Terraform variables (`model_id`, `embedding_model_id`) recorded in deployment evidence; changing the embedding model requires re-ingest.
- One container image on Cloud Run (service and ingest job), Firestore Native for saved entries, Cloud Storage for the PDF and index, Secret Manager for the access key, Artifact Registry for images.
- Tests: pytest, FastAPI TestClient, Firestore emulator, Playwright (Python) with axe-core for UI and accessibility.

### Interfaces

Contract file: [contracts/openapi.yaml](contracts/openapi.yaml) (frozen at approval; changes go through architecture). Summary:

| Method and path | Purpose | Success | Failures |
| --- | --- | --- | --- |
| `GET /healthz` | Liveness and readiness; 200 only when the index is loaded | 200 `{status, index_version, build}` | 503 index not loaded |
| `POST /api/session` | Exchange the access key (from the link fragment) for an HttpOnly cookie | 204 + cookie | 401 wrong key |
| `POST /api/ask` | Answer a question; stores nothing | 200 `AskResult` | 400 validation, 401, 429 daily cap, 502 model failure, 503 not ready |
| `GET /api/entries` | Saved entries, newest first | 200 list | 401 |
| `POST /api/entries` | Save `{question, answer, citation_ids}`; server resolves citations from the index | 201 entry | 400 (empty fields or unknown citation ID), 401 |
| `PATCH /api/entries/{id}` | Edit question and/or answer; citation is not accepted | 200 entry | 400 empty value, 401, 404 |
| `DELETE /api/entries/{id}` | Permanent delete | 204 | 401, 404 |
| `GET /`, `/saved`, static files | Web UI shell (contains no data) | 200 | none |

`AskResult.status` is one of `answered_full`, `answered_partial`, `out_of_scope`, `no_passage`, `clarify`, each mapping to one UX answer panel state (UX-007, UX-010 to UX-014). `answered_*` always carries at least one citation; out-of-scope and no-passage carry no answer, citation or save option (UX-011). Errors use `{error: <code>, message}`; the UI maps 502/503 and network failures to the Error state with Retry (UX-014), keeping the question.

Request limits: question up to 2000 characters, clarification reply up to 1000, entry answer up to 20000; blank after trim is rejected (UX-004, UX-016).

### Failure contracts in the answer service

- Citations are never produced by the model as text. The model returns chunk IDs; the server keeps only IDs that were in the retrieved set and builds the citation line (chapter, section heading, page label or range) from index metadata. An `answered_*` result with no valid ID becomes `no_passage` (BR-002, AC-002, UX-006).
- The response schema is built per request: `clarify` is offered only in Scenario mode when no clarification was given yet, so a second clarification cannot be returned (BR-004, UX-012).
- Content the model marks as not stated by the book is returned in `not_from_book` and is never attached to a citation (BR-013, UX-013).
- Partial answers return `supported`, `open` and `no_rule` (BR-005, UX-007).
- Model timeout 60 s, request timeout 90 s; no server-side retry beyond the SDK default; the UI Retry resubmits (UX-014).

## Data and security

### Data lifecycle

| Data | Where | Created | Retained | Deleted |
| --- | --- | --- | --- | --- |
| Book PDF | `gs://<project>-corpus/source/` (private) | Owner uploads after BR-012 statement (recorded A2) | Until the owner deletes it | Owner deletes object; versioning keeps noncurrent copies 30 days |
| Index | `gs://<project>-corpus/index/<pdf-sha256>-<utc>/` + `index/current` pointer | Ingest job | Last 3 versions (lifecycle rule) | Older versions by lifecycle |
| Saved entry | Firestore `entries/{id}`: question, answer, citation (chapter, section, page, chunk IDs), created_at, updated_at | Save (UX-008) | Until the owner deletes (no expiry, UX-018) | Hard delete (UX-017); see PITR note |
| Question, answer not saved | Request memory only | Ask | Not stored; not logged | Ends with the request (AC-008, UX-009) |
| Access key | Secret Manager `access-key` | Owner adds a version | Latest enabled version | Rotation disables the old version |
| Logs | Cloud Logging `_Default` (30 days) | Request metadata, status, latency, token counts | 30 days | Automatic |

Logging rule: the app never logs request or response bodies, questions, answers or the key. Cloud Run request logs hold method, path and status only (the key travels in a URL fragment and a cookie, neither of which is logged).

PITR note: Firestore point-in-time recovery (7 days) is enabled in production so an accidental bulk delete or bad deploy can be recovered. A deleted entry is gone from the app and from storage reads immediately, but remains recoverable by the project owner for up to 7 days. This is an owner decision (open question 3); disabling PITR makes deletion final at the cost of data recovery.

Vertex AI note: questions and retrieved passages are sent to Vertex AI in the owner's project (covered by the A2 owner statement). Vertex AI does not use the data for training; it may hold transient caches. If the owner requires zero data retention at the provider, the project-level caching opt-out is applied in bootstrap (open question 4).

### Identity and access (ADR-004, RK-A)

- Owner: private link `https://<service-url>/#k=<key>`. The UI posts the fragment key to `/api/session`, receives a cookie (`HttpOnly; Secure; SameSite=Strict; Path=/; Max-Age=30 days`) holding the key, and removes the fragment from the address bar. The key is 256 bits of randomness, compared in constant time. All `/api/*` routes except `/api/session` require the cookie.
- Rotation: add a new Secret Manager version, disable the old one, deploy a new revision; the old link and cookies stop working.
- This keeps the owner's choice (BR-015, no sign-in) and makes the link revocable. It does not prove identity: anyone holding the link or cookie has full access. The alternative, Identity-Aware Proxy limited to the owner's Google account, removes that exposure but adds a Google sign-in. The owner decides at this gate (open question 1).
- Workloads use service accounts, no keys: runtime SA (Firestore user, corpus read, Vertex user, read of `access-key`), ingest SA (corpus write, Vertex user). CI uses Workload Identity Federation (ADR-005).

### Threat model (factory-threat-modeling)

Assets: saved entries (confidentiality, integrity), book text (licensed content), access key, GCP spend, deployment pipeline and Terraform state. Trust boundaries: browser to Cloud Run (public internet), Cloud Run to Vertex AI/Firestore/GCS (Google IAM), GitHub Actions to GCP (OIDC federation), owner workstation to GCP (owner IAM). Likelihood and impact are qualitative for a single-user personal tool with low failure cost (A13).

| # | Scenario | Boundary | Impact | Likelihood | Mitigation and verification | Residual |
| --- | --- | --- | --- | --- | --- | --- |
| T1 | Link or cookie leaks (forwarded, shoulder-surfed, browser sync); holder reads, edits or deletes entries, extracts book passages, runs up spend | Internet to Cloud Run | Medium | Low | Revocable key; daily ask cap (`ask_daily_limit`, default 200) with max 1 instance; no export; Referrer-Policy no-referrer; key in fragment not URL path. Test: 401 without/with wrong cookie; rotation test in dev | Accepted by owner or replaced by IAP (Q1) |
| T2 | Key brute force | Internet | Medium | Very low | 256-bit key, constant-time compare, Cloud Run rate of failed attempts visible in logs | Negligible |
| T3 | Prompt injection in the question makes the model ignore grounding or invent citations | Browser to model | Medium (misleading advice, BR-013) | Medium | Citations resolved server-side from retrieved IDs only; structured output; out-of-book content labelled; owner verifies every answer (rubric). Test: fake model returns unknown IDs and is rejected; trial probes | Model may still paraphrase wrongly; caught by owner verification (BR-010) |
| T4 | Stored or model text renders as script (XSS) | Browser | Medium | Low | UI uses `textContent` only; CSP `default-src 'self'; frame-ancestors 'none'`; no inline script. Test: entry containing `<script>` renders as text (Playwright) | Low |
| T5 | Cross-site request changes entries (CSRF) | Browser | Medium | Low | SameSite=Strict cookie; API accepts only `application/json`. Test: form-encoded POST rejected | Low |
| T6 | Corpus bucket or state bucket made public | GCP | High (licensed text, state) | Low | Uniform access, public access prevention enforced in Terraform; trivy config scan in CI | Low |
| T7 | Stolen CI credentials deploy or change infrastructure | GitHub to GCP | High | Low | No SA keys; WIF provider conditions bind dev deployer to `refs/heads/development`, prod deployer to `refs/heads/main`, planner read-only; actions pinned by SHA; exact-head human gates | Deployer SA is powerful inside its project (needed for Terraform) |
| T8 | Dependency or image compromise | Build | High | Low | `uv.lock` with hashes, pip-audit, trivy image scan, base image pinned by digest, Dependabot | Low |
| T9 | Spend exhaustion or denial of service | Internet | Low to medium (A13, BR-016) | Low | Max instances 1, concurrency 8, daily cap, billing report after trial (AC-014); budget alert once the owner sets the ceiling (A9) | Best effort availability accepted (BR-016) |
| T10 | Data kept beyond selection (logs, caches) | Cloud Run, Vertex AI | Low | Medium | No body logging (test asserts no question text in captured logs); Vertex caching opt-out if required (Q4) | Provider-side transient caches unless opted out |
| T11 | Secret values in Terraform state | Terraform | High | Low | Terraform creates the secret container only; the value is added by the owner with `gcloud`; state bucket private and versioned | Low |

### Twelve-factor assessment (factory-twelve-factor-app)

| Factor | Decision |
| --- | --- |
| Codebase, dependencies | One repo, one image; `uv.lock` with hashes |
| Config | Environment variables from Terraform; key from Secret Manager; no config in code |
| Backing services | Firestore, GCS, Vertex AI addressed by env config |
| Build, release, run | Image built once per development commit, identified by digest, promoted unchanged to production (ADR-006) |
| Processes | Stateless; index is a read-only cache loaded at start; no sessions on the server |
| Port binding, concurrency | uvicorn on `$PORT`; horizontal scaling not needed (max 1 instance is a cost and cap decision, not a correctness need) |
| Disposability | Startup loads index (target under 10 s), SIGTERM handled by uvicorn |
| Dev/prod parity | Same image and Terraform in two projects; only tfvars differ |
| Logs | JSON to stdout, metadata only |
| Admin processes | Ingest is a Cloud Run job from the same image |

## Architecture models

- Component: [component-archivist.puml](component-archivist.puml) (ADR-001, ADR-002, ADR-003)
- Class (domain and contract types): [class-archivist.puml](class-archivist.puml) (ADR-002, ADR-003)
- Sequence (access, ask with one clarification, save, edit, delete): [sequence-archivist-ask-and-save.puml](sequence-archivist-ask-and-save.puml) (ADR-002, ADR-004)
- Deployment (two projects, CI, Terraform state): [deployment-archivist.puml](deployment-archivist.puml) (ADR-005, ADR-006), with the phase's Archify visual [deployment-archivist.archify.html](deployment-archivist.archify.html)

PlantUML is not installed here, so the sources were not rendered; this is recorded in the PR.

## Non-functional requirements

| NFR | Target | Source | Verification |
| --- | --- | --- | --- |
| Answer latency | Warm ask p95 under 20 s; cold start adds under 10 s; leaves the owner over 90 s of the 2 min budget for checking | BR-010, AC-012 | Timed in dev smoke and the trial |
| Citation validity | 100 percent of shown answers carry a resolvable chapter, section and page | BR-002, AC-002, UX-006 | Unit tests on resolution; owner check in trial |
| Grounding | Only book passages used; out-of-book content labelled | BR-007, BR-013, AC-005, AC-009 | Contract tests with fake model; trial probes |
| Retention | Only saved entries persist; no question or answer in logs | BR-006, AC-008, UX-009 | Emulator test counts documents; log-capture test |
| Accessibility | WCAG 2.2 AA; no serious axe violations | UX-020 | Playwright + axe in CI; manual keyboard pass |
| Availability | Best effort, no SLA, no uptime check | BR-016, AC-020 | Absence of uptime check and SLA |
| Cost | Scale to zero; expected low single-digit USD per month at a few uses a week (not measured yet) | BR-011, AC-014 | Billing report after trial |
| Scale | One user, under 200 entries, about 3000 chunks | BR-006, BR-008 | Not load tested (not needed) |
| Security | Threat model mitigations above | BR-015, RK-A | CI security jobs and tests listed below |

## Test strategy (factory-test-strategy-design)

Highest risks: wrong or invented citations, answers that go beyond the book, retention beyond selection, and access exposure. Answer quality itself is only measurable by the owner trial; automated tests prove the contracts around the model with a fake model, and the trial proves quality.

| AC / UX | Test | Level | Environment / artifact | Expected evidence |
| --- | --- | --- | --- | --- |
| AC-002, AC-016, UX-006 | Citation resolution keeps only retrieved IDs; `answered_*` without valid ID becomes `no_passage`; citation line format | Unit | CI, fake model | pytest results |
| AC-016, BR-014 | Ingest of a generated fictional PDF with outline and page labels yields correct chapter, section, page per chunk | Integration | CI fixture PDF (fictional text, BR-009) | pytest results |
| AC-003, UX-005 | Each Study form sends its form instruction and renders the result | Unit + E2E | CI, fake model | pytest, Playwright |
| AC-004, AC-005, UX-012 | `clarify` offered only on first Scenario call; second call schema excludes it; UI shows one clarification | Unit + E2E | CI, fake model | pytest, Playwright |
| AC-006, UX-007 | Partial result renders supported, open and no-rule line | E2E | CI, fake model | Playwright |
| AC-009, UX-011 | Out-of-scope and no-passage show notice, no answer, citation or Save | E2E | CI, fake model | Playwright |
| AC-007, UX-008 | Save stores exactly question, answer, citation | Integration | Firestore emulator | pytest reads stored doc |
| AC-008, UX-009 | Ask without save leaves zero documents; no question text in captured logs | Integration | Firestore emulator, log capture | pytest |
| AC-017, UX-016, UX-017, UX-018 | Edit refuses empty values and citation changes; delete removes the doc; no expiry fields or TTL policy exist | Integration + E2E | Emulator, Playwright | pytest, Playwright, Terraform has no TTL |
| UX-015 | Empty, one and many entries listed newest first | E2E | CI | Playwright |
| UX-001, UX-002, AC-010 | No sign-in, share or export controls; examples fictional | E2E | CI | Playwright DOM scan |
| UX-004, UX-010, UX-014 | Empty question blocked client and server side; loading state; forced 502 shows alert and Retry keeps text | E2E + unit | CI | Playwright, pytest |
| UX-020 | axe on each screen and state; keyboard-only ask, save, edit, delete | E2E + manual | CI; manual on dev | Playwright report; recorded manual pass |
| BR-015, T1, T2, T5 | 401 without or with wrong cookie; JSON-only; key rotation invalidates old cookie | Unit + dev check | CI; dev after rotation | pytest; dev evidence |
| T4 | Entry with markup renders as text | E2E | CI | Playwright |
| Infrastructure | `terraform fmt -check`, `validate`, `tflint`, trivy config; plan reviewed on PR | Static | CI | Job logs, plan comment |
| Deployment | Candidate smoke: `/healthz` 200 with index version, session with key, `GET /api/entries` 200, one fixed generic `POST /api/ask` returns a valid status | Smoke | Candidate revision tag URL in each env | Workflow log |
| AC-001, AC-012, AC-013, AC-002, AC-005, AC-006, AC-009 | Owner trial: 10 questions, 5 scenarios, rubric | Manual | Production (or dev, owner's choice) with the real book index; image digest recorded | Owner scoring sheet (outside the app) |
| AC-014 | Spend reported after trial | Manual | Billing report | Owner record |

Commands (implementation provides them; missing checks keep work incomplete): `uv run ruff check . && uv run ruff format --check .` (lint, includes bandit rules), `uv run pytest` (unit, integration with emulator), `uv run pytest tests/e2e` (Playwright, axe), `docker build .` (build), `uv run pip-audit` and `trivy image` / `trivy config infra` (security), `terraform fmt -check -recursive infra && terraform -chdir=infra/app validate && tflint --chdir infra/app` (terraform).

Coverage limits: no automated check of answer truth against the real book (the trial does that); no load test; Vertex behaviour is faked in CI and exercised only in smoke and trial.

## CI and delivery

GitHub Actions, `permissions: contents: read` by default, `id-token: write` only on jobs that federate to GCP. Actions pinned by commit SHA.

| Workflow | Trigger | Jobs (required check names) |
| --- | --- | --- |
| `ci.yml` | `pull_request` to `development`, `epic/**`, `main` | `lint`, `test` (unit + emulator + e2e), `build`, `security`, `terraform` |
| `terraform-plan.yml` | `pull_request` touching `infra/**` | `plan-dev` (and `plan-prod` on PRs into `main`): planner SA, `-lock=false`, plan summary posted to the PR with destroy actions highlighted |
| `deploy-dev.yml` | `push` to `development` | build and push `sha-<commit>` to dev Artifact Registry, `terraform apply` dev, deploy candidate, smoke, shift traffic |
| `deploy-prod.yml` | `push` to `main` | resolve the development commit (`HEAD^2` of the promotion merge), copy that digest from dev to prod registry, `terraform apply` prod, deploy candidate, smoke, shift traffic |
| `repository-checks` (factory) | existing | `workflow-lint`, `tracked-build-output` |

Artifact identity: OCI image digest `sha256:...` built from one development commit; the tag `sha-<40-char commit>` is a lookup, the digest is what is deployed. The production promotion PR records the digest. Promotion PRs must use a merge commit so `HEAD^2` is the reviewed development commit; otherwise the workflow fails before deploying.

`.gitignore` for the stack (added by implementation): `.venv/`, `__pycache__/`, `.pytest_cache/`, `.ruff_cache/`, `dist/`, `*.egg-info/`, `.terraform/`, `*.tfstate*`, `tfplan`, `*.tfvars` except committed `*.tfvars.example`, `test-results/`, `playwright-report/`, `.archify/`. `.terraform.lock.hcl` is committed.

## Deployment and operations

| Concern | Development | Production |
| --- | --- | --- |
| GCP project | `archivist-dev-<suffix>` (owner creates, links billing) | `archivist-prod-<suffix>` |
| Trigger | Human-approved merge into `development` | Human-approved production PR merged into `main` |
| Corpus | Real book index ingested by the owner (A2 covers storage), or the fictional fixture if the owner prefers to keep one copy | Real book index |
| Firestore PITR | Off | On, 7 days (Q3) |
| Region | `europe-west1` (variable; Q5) | same |

Deploy mechanism (ADR-006): Terraform owns the service, job, IAM and settings; the image is rolled by `gcloud run deploy --image <digest> --no-traffic --tag cand-<short-sha>`. The candidate's tag URL is smoke-tested; only on success does traffic move with `gcloud run services update-traffic --to-revisions=<new>=100`, and the ingest job image is updated to the same digest.

Health checks: Cloud Run startup probe and liveness on `/healthz` (200 only when the index is loaded). The smoke test is listed in the test strategy.

Failure handling and rollback:
- Smoke fails on the candidate: no traffic moved; workflow fails; production remains on the previous revision; the failing revision is left without traffic for diagnosis. A defect follows triage.
- Fault found after traffic moved: `gcloud run services update-traffic archivist --to-revisions=<previous-revision>=100` (seconds, no rebuild), then a fix or revert PR through the normal gates. In production this rollback is an emergency step recorded in the release record; the follow-up fix uses the hotfix process.
- Bad index: move `index/current` back to the previous version and roll a new revision (`gcloud run services update archivist --update-env-vars INDEX_REFRESH=<utc>`); old index versions are retained (last 3).
- Data: Firestore PITR restore in production (`gcloud firestore databases restore` or export from a PITR timestamp) for bulk loss; single entries are not restored by design (no undo, BR-006) unless the owner asks.
- Schema migration: none in this design; entries are schemaless documents with a `schema_version: 1` field so a later change can migrate in place.
- Infrastructure failure: see Terraform recovery.

Observation: Cloud Run metrics (request count, 5xx, latency, instance count) and logs in each project; no uptime check or SLA (BR-016, AC-020). Operations reviews them; a budget alert is added once the owner sets the recurring ceiling (A9, AC-014).

Re-ingest (new PDF printing or embedding model): owner uploads, runs `gcloud run jobs execute archivist-ingest --region <r> --wait`, checks the job log (chunk count, outline coverage), then rolls a revision. A new source (TOGAF) is a separate architecture change and repeats the trial (AC-018).

## Terraform for cloud (ADR-005)

Layout: `infra/bootstrap/` (once per environment, applied by the owner) and `infra/app/` (both environments, applied by CI). Environment selection by `-backend-config=env/<env>.backend.hcl` and `-var-file=env/<env>.tfvars`. Terraform `>= 1.6`, `hashicorp/google` pinned with `.terraform.lock.hcl`.

Managed resources:
- Bootstrap (per project): state bucket `<project>-tfstate` (versioning, uniform access, public access prevention, noncurrent versions kept 30 days); Workload Identity pool and GitHub OIDC provider with `attribute_condition` on `assertion.repository == "issacamara/archivist"`; service accounts `deployer` (WIF principal restricted to the env's branch ref) and `planner` (any ref of this repo, read-only); required API enablement. Bootstrap state lives in the same bucket under `bootstrap/` after `terraform init -migrate-state`.
- App: `google_project_service` set; Artifact Registry repo (cleanup keeps 10 recent images); corpus bucket (private, versioning, lifecycle); Firestore Native `(default)` database with delete protection and PITR per env; Secret Manager secret `access-key` (no version); runtime and ingest service accounts with `google_project_iam_member` and resource-level bindings only (never `google_project_iam_policy`); `google_cloud_run_v2_service` (min 0, max 1, concurrency 8, 1 vCPU, 1 GiB, startup probe, `deletion_protection = true`, `ignore_changes` on image, traffic and client fields); `allUsers` invoker (required by no-sign-in access; the app enforces the key); `google_cloud_run_v2_job` for ingest; in prod, reader on the dev Artifact Registry repo for the prod deployer (digest promotion).

State, access, locking: GCS backend `bucket = <project>-tfstate`, `prefix = app` (or `bootstrap`); GCS native locking; versioned objects for recovery. State access: deployer SA (object admin), planner SA (object viewer, plans with `-lock=false`), owner. No secret values in state.

Credentials: GitHub Actions authenticate with `google-github-actions/auth` via WIF; no SA keys anywhere. The owner uses their own `gcloud` login for bootstrap and break-glass.

Review and apply: a PR touching `infra/**` gets `fmt`, `validate`, `tflint`, trivy config and a speculative plan posted to the PR; the reviewer checks destroy and IAM changes. The human merge decision approves that head. After merge, `deploy-dev.yml` (or `deploy-prod.yml`) runs `terraform plan -out=tfplan` and `terraform apply tfplan` with the deployer SA; the apply refuses to continue if the plan contains a destroy of the Firestore database, corpus bucket or state bucket (guard step on `terraform show -json`), which then needs an explicit human change.

Infrastructure verification: after apply, `terraform plan -detailed-exitcode` returns 0 (no drift), the service URL answers `/healthz`, and IAM spot checks (`gcloud run services get-iam-policy`) show only the expected invoker.

Recovery: failed apply leaves the lock released by Terraform; a stuck lock is removed with `terraform force-unlock <id>` by the owner after confirming no apply runs. Corrupt state is restored from the previous object version in the state bucket. Deleted protected resources are blocked by `deletion_protection` and the destroy guard. Lost WIF configuration is re-applied from `infra/bootstrap` by the owner.

Prerequisites the owner performs (account actions an agent must not take): create the two projects and link billing; run bootstrap with their own credentials; add the `access-key` secret version; upload the PDF; run the first ingest.

## Decisions and approval

| ADR | Decision | Main alternative rejected |
| --- | --- | --- |
| [ADR-001](adr/ADR-001-cloud-run-single-service.md) | One Python container on Cloud Run serving UI and API, scale to zero | Separate static hosting plus API; GKE; App Engine |
| [ADR-002](adr/ADR-002-grounded-answers-in-memory-retrieval.md) | Vertex embeddings with an in-memory index loaded from GCS; Gemini structured output; server-side citations | Vertex Vector Search, pgvector, whole-book long context |
| [ADR-003](adr/ADR-003-firestore-saved-entries.md) | Firestore Native for saved entries | Cloud SQL, JSON object in GCS |
| [ADR-004](adr/ADR-004-access-by-secret-link.md) | Revocable secret link and cookie (proposed; owner decides RK-A) | IAP with Google sign-in; plain unprotected URL |
| [ADR-005](adr/ADR-005-terraform-projects-state-and-identity.md) | Two projects, GCS state with locking, WIF, bootstrap by owner | One project with prefixes; SA keys |
| [ADR-006](adr/ADR-006-digest-promotion-verify-before-traffic.md) | Build once, promote digest, smoke candidate before traffic, traffic rollback | Rebuild per env; Terraform-managed image; Cloud Deploy |

Approval: Pending. The human architecture gate records the decision against the PR head SHA. Downstream orchestration and stack implementation wait for it.

## Open questions

1. RK-A (owner, this gate): accept the revocable secret link (ADR-004, default) or require IAP with the owner's Google account?
2. BR-014 (owner): exact edition and printing; whether the citation page is the PDF page label (default) or the physical page index. Checked on a sample at first ingest.
3. Firestore PITR in production (owner): on for 7 days (default, recoverability) or off (deletion final immediately)?
4. Vertex AI data caching opt-out (owner): apply zero data retention at project level? Default: not applied; transient provider caching accepted under A2.
5. Region (owner): `europe-west1` default; confirm or name a region for data residency.
6. Dev corpus (owner): real book in dev (default) or fictional fixture only.
7. Recurring cost ceiling after the trial (A9): adds a billing budget alert in Terraform.
8. Project IDs and billing account (owner): needed before bootstrap.
9. Branch protection: on a free private repository the human gates are advisory (operating guide); recorded, not solved here.
