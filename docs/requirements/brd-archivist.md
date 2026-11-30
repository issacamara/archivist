# BRD: Archivist

## Identity

- Artifact ID: BRD-archivist (version recorded by PR head SHA; this file carries no approval status)
- Owner: sf-business-agent (author); human business gate: repository owner
- Status: Draft for business review (status after the decision lives in the decision comment and PR)
- Purpose: Business requirements for a single-user assistant over the owner's digital copy of DAMA-DMBOK2 (2nd ed.)

## Sources

- Intake result from sf-intake-agent (type:feature, Idea), relayed in the Business phase request. No intake record file exists in the repository (`docs/intake` is absent) and no intake PR is merged. See Approval and questions.
- Owner source requirements: study questions (Appendix A, 10) and practical scenarios (Appendix B, 5), as read by the intake agent.
- Factory revision `a0b00b49b3438a60741c8563c424a0982c2e6a67` (`.factory.json`).
- Skill used: `factory-business-domain-elicitation` (`skills/business-domain-elicitation/SKILL.md`, factory SHA above, catalog `version: git-commit`). Domain bank applied: Generic only (no domain bank fits a personal knowledge assistant); extra probes from the data-sensitivity and copyright angle.

## Related records

- Delivery PR: recorded in the PR body once opened (BR-IDs below are the traceability anchors).
- Models: `use-case-archivist.puml`, `activity-archivist-answer-and-save.puml` plus Archify visual of the activity (see Business models).
- No issue, ADR or UX record exists yet.

## Problem, outcomes and users

Problem: The owner needs reliable, citable answers from DAMA-DMBOK2 across its 11 knowledge areas, and help applying it to practical situations. Searching a long book by hand is slow, and a general-purpose answer that sounds right but is not in the book is a real risk.

User: one person, the owner (single user, personal use). Payer and approver and auditor are the same person. No colleague access.

Outcomes:
1. A study question gets an answer the owner can verify against a cited chapter and section quickly.
2. A practical scenario gets a recommended first step when the book supports one, and an honest statement when it does not.
3. Useful answers can be kept, and only those.

Without the system today: manual lookup in the digital copy. Failure cost: wasted time, or acting on advice wrongly attributed to the book.

## Scope and business rules

In scope: one source (the owner's DAMA-DMBOK2 2nd ed. digital copy), English, all 11 knowledge areas, study mode (explanation, example, reference), practical-scenario mode, saved answers, trial on a computer with internet access.

Exclusions (confirmed at intake): other sources, editions and languages (TOGAF is a candidate for later, not blocking); colleague access; sharing and export; confidential records; automatic retention of full conversations; phone and offline use.

Business rules (confirmed by owner at intake unless marked):
- R1 Every answer cites chapter and section. Page only if stable (BR-002).
- R2 A partial answer states what the book supports and what is left open (BR-005).
- R3 When the book gives no sequence or selection rule, say so (BR-005, BR-013).
- R4 Practical mode: recommend a first step only when the source supports it; ask at most one focused clarification, only when a missing fact matters; say when the book leaves the choice open (BR-004).
- R5 Test and example content uses generic names and fictional values only (BR-009).
- R6 Retain only entries the user selects: question, answer, citation (BR-006).
- R7 Assumed: out-of-scope questions (not in this book) are declined or flagged, not answered from general knowledge as if from the book (BR-007).

Edge cases handled by assumption: question spans several knowledge areas (cite each); passage not found (say so, no invented citation); user selects nothing (nothing stored); user wants to delete a saved entry (owner can remove it, assumed).

## Requirements

| ID | Requirement | Priority | Source | ACs |
| --- | --- | --- | --- | --- |
| BR-001 | Answer study questions on any of the 11 DAMA-DMBOK2 knowledge areas. | Must | Intake | AC-001 |
| BR-002 | Each answer cites chapter and section of the owned edition, and page when stable. | Must | Intake | AC-002 |
| BR-003 | Study mode offers explanation, example and reference. | Must | Intake | AC-003 |
| BR-004 | Practical mode recommends a first step when supported, asks one focused clarification only when a missing fact matters, and says when the book leaves the choice open. | Must | Intake | AC-004, AC-005 |
| BR-005 | Partial answers separate supported from open; state when the book gives no sequence or selection rule. | Must | Intake | AC-006 |
| BR-006 | The user can save a selected answer (question, answer, citation); nothing else is retained, including full conversations. | Must | Intake | AC-007, AC-008 |
| BR-007 | Answers are based only on the owned DAMA-DMBOK2 2nd ed., in English; out-of-scope requests are flagged. | Must | Intake / assumed R7 | AC-009 |
| BR-008 | Single user, personal use, on a computer with internet access; no phone or offline, no sharing or export. | Must | Intake | AC-010 |
| BR-009 | No confidential records; examples and trial inputs use generic names and fictional values. | Must | Intake | AC-011 |
| BR-010 | Trial gate: at least 8 of 10 study questions verified correct, each in under 2 minutes; at least 4 of 5 practical scenarios judged helpful with supporting citation. Both must pass. | Must | Intake | AC-012, AC-013 |
| BR-011 | A recurring cost ceiling is set by the owner after the trial and respected. | Should | Intake (open) | AC-014 |
| BR-012 | Before the book text is sent to an external model or stored/indexed in the cloud, the owner's statement on the personal-use terms for their copy is recorded (owner statement, not a legal conclusion). | Must (gate) | Intake risk | AC-015 |
| BR-013 | Never present a plausible action that the book does not state as a DAMA recommendation. | Must | Risk | AC-006, AC-005 |
| BR-014 | The exact edition and printing of the owned copy is identified so citations are stable. | Must | Intake risk | AC-016 |

## Acceptance criteria

Verification approach: owner-run trial using the 10 Appendix A questions and 5 Appendix B scenarios, scored with the rubric below. Rubric is assumed pending owner confirmation.

Rubric (assumed):
- Verified correct: the owner opens the cited passage and the answer's claims match it, with no claim unsupported by it. Partial credit is not counted; an honest "book does not say" counts as correct only if the book indeed does not say.
- Timing: starts at question submission, ends at the owner's verdict, and includes the passage check.
- Helpful scenario: (a) the first step or the open-choice statement is backed by a cited passage; (b) any non-book content is labelled as not from the book (BR-013); (c) at most one clarification, and only on a fact that matters; (d) the owner would act on it or find it a useful starting point.

| ID | Criterion (observable) | BR | Verification |
| --- | --- | --- | --- |
| AC-001 | The 10 agreed Appendix A questions cover all 11 knowledge areas (Q10 pairs Metadata Management and Data Quality) and each returns a book-based answer. Extra questions are optional and not scored unless the owner agrees. | BR-001 | Trial |
| AC-002 | 100 percent of trial answers show chapter and section that exist in the owned copy; no invented citation. | BR-002 | Owner checks each citation |
| AC-003 | A study question can be answered in each form: explanation, example, reference. | BR-003 | Spot check across the trial |
| AC-004 | Where the book supports a first step, the scenario answer gives it with citation. | BR-004 | Appendix B scenarios |
| AC-005 | Where the book leaves choice open, the answer says so rather than naming a winner; a clarification appears at most once per scenario, only for a fact that changes the answer. | BR-004, BR-013 | Appendix B scenarios 3 and 4 as likely probes |
| AC-006 | A partial answer lists supported and open parts; with no sequence or selection rule in the book, the answer says so. | BR-005, BR-013 | Owner review, including at least one probe where no rule exists |
| AC-007 | Saving an answer stores exactly question, answer and citation. | BR-006 | Save, then inspect stored entry |
| AC-008 | After a session with no save, no question or answer remains stored; unselected content is not retained. | BR-006 | Inspect storage after session |
| AC-009 | A question outside the book is flagged as not covered, not answered as DAMA content. | BR-007 | One out-of-scope probe |
| AC-010 | Trial runs on a computer with internet access; no sharing or export function exists. | BR-008 | Trial record and feature check |
| AC-011 | Trial inputs contain only generic names and fictional values. | BR-009 | Inputs review |
| AC-012 | At least 8 of 10 study questions verified correct, each within 2 minutes (rubric). | BR-010 | Trial scoring sheet |
| AC-013 | At least 4 of 5 practical scenarios judged helpful with supporting citation (rubric). | BR-010 | Trial scoring sheet |
| AC-014 | Owner states a monthly cost ceiling after the trial; measured run cost is at or under it. | BR-011 | Owner decision plus cost record |
| AC-015 | The owner statement on personal-use terms (below) is recorded before the trial uses real book text; it covers cloud storage or indexing and sending passages to an external model. | BR-012 | Owner statement recorded in this BRD and the decision comment |
| AC-016 | Edition, printing and the citation scheme (chapter, section, page when stable) are written down. | BR-014 | Owner confirmation |

## KPIs

| KPI | Measurement source | Baseline | Target | Period |
| --- | --- | --- | --- | --- |
| Study accuracy | Trial scoring sheet | None (manual lookup) | at least 8 of 10 verified correct | One trial |
| Study time per question | Owner timing, submission to verdict | Not known | under 2 min each | One trial |
| Scenario helpfulness | Trial scoring sheet | None | at least 4 of 5 helpful with citation | One trial |
| Citation validity | Owner check | None | 100 percent of answers have a real chapter and section | One trial |
| Unsupported advice labelled | Owner review | None | 0 plausible actions presented as DAMA guidance | One trial |
| Recurring cost | Provider billing | None | At or below owner ceiling (TBD) | Monthly after trial |
| Retained data | Storage inspection | None | Only selected entries | After each trial session |

Trial results are pending; no KPI value is claimed yet.

## Business models

- Use cases: `docs/requirements/use-case-archivist.puml`
- Core activity: `docs/requirements/activity-archivist-answer-and-save.puml`
- Archify visual (one per phase PR, for the activity): `docs/requirements/activity-archivist-answer-and-save.archify.html`, with source JSON and receipts alongside (`*.archify.finalize.json`, `*.finalize-summary.json`, `*.browser-check.json`, `*.delivery.json`). Finalize passed all four gates (Archify 3.0.1, showcase). Fidelity note: the visual places the clarification as a branch off Compose answer; the PlantUML asks it before retrieval, and the visual omits the multi-area and no-passage edge cases.

## Traceability to thresholds

Intake threshold "8 of 10 study questions verified correct in under 2 min each" -> BR-010 -> AC-012, KPI Study accuracy and Study time. Intake threshold "4 of 5 scenarios helpful with citation" -> BR-010 -> AC-013, KPI Scenario helpfulness. Both must pass; either failing fails BR-010.

## Risks

| Risk | Affects | Mitigation in requirements |
| --- | --- | --- |
| Plausible action presented as a DAMA recommendation (the assistant fills gaps from general knowledge) | BR-004, 005, 013 | AC-005, AC-006; rubric criterion (b); KPI "Unsupported advice labelled" |
| Invented or wrong citation | BR-002 | AC-002 100 percent check |
| Trial thresholds depend on owner judgment | BR-010 | Rubric above; owner confirms it |
| Copyright or personal-use terms prohibit sending passages to an external model or cloud indexing | BR-012 | Owner states the terms cover it (AC-015). Recorded as the owner's statement, not a legal conclusion; residual risk stays with the owner |
| Edition or printing mismatch breaks citations | BR-014 | AC-016 |
| Hosting expectation conflicts with factory target (GCP) | BR-008 | Resolved: owner accepts GCP target, no exception (A1) |
| Cost grows past owner expectation | BR-011 | Ceiling set after trial |
| Stored entries contain real confidential details typed by the owner | BR-006, 009 | BR-009 rule; save only on selection |
| Passing 8/10 on a small sample overstates quality | BR-010 | Accepted: trial sample is the owner's chosen gate |

## Interview and decision log

No interview was available at first draft; recommended answers were applied as assumptions and listed first for the approval gate (operating guide step 6). Date of all entries: 2026-11-29. Answered by: sf-business-agent unless noted.

Assumptions still awaiting confirmation: A3, A7. Deferred: A9, A10. Owner decisions of 2026-11-30 are marked Confirmed.

| # | Question | Assumed answer | Status | BR-IDs |
| --- | --- | --- | --- | --- |
| A1 | Hosting. | Owner decision: accept the factory GCP target, no exception. Access stays single-user. | Confirmed (owner, 2026-11-30) | BR-008 |
| A2 | Copyright and data flow. | Owner statement: the terms for their copy cover cloud storage or indexing and sending passages to an external model. Recorded as the owner's statement; no legal conclusion is drawn by the factory. | Confirmed (owner statement, 2026-11-30) | BR-012 |
| A3 | Edition and printing. | Owner supplies it; citations use chapter and section, plus page only when stable. | Assumed | BR-002, BR-014 |
| A4 | Rubric for verified and helpful. | Owner: keep the drafted rubric under Acceptance criteria. | Confirmed (owner, 2026-11-30) | BR-010 |
| A5 | Does approval cover requirements only, with the trial as acceptance gate? | Owner: yes. Approving this BRD approves requirements only; BR-010 is met only by trial results, still pending. | Confirmed (owner, 2026-11-30) | BR-010 |
| A6 | Does "under 2 min each" apply to every question? | Owner: yes, to each of the 10 questions. | Confirmed (owner, 2026-11-30) | BR-010 |
| A7 | Out-of-scope handling and deleting a saved entry. | Out-of-scope is flagged; owner may delete saved entries. | Assumed | BR-007, BR-006 |
| A8 | Covering 11 areas. | Correction by owner: the 10 Appendix A questions already cover all 11 areas (Q10 pairs Metadata Management and Data Quality). My earlier assumption of an extra 11th question was wrong and is removed. The 10 agreed questions are the scored set; extra questions are optional and unscored unless the owner agrees. | Confirmed (owner, 2026-11-30) | BR-001, BR-010 |
| A9 | Cost ceiling. | Deferred until after the trial. | Deferred | BR-011 |
| A10 | Next titles for expansion. | TOGAF candidate; deferred, not blocking. | Deferred | None |

Confirmed (by owner at intake, relayed): single user, English only, one edition, 11 areas, citation form, save selected answers, two modes, acceptance thresholds, exclusions, generic names and fictional values, retain only selected entries, computer with internet. Affected: BR-001 to BR-010.

Domain and compliance: no regulated data in scope. The only exposure is copyright and licence terms of the book, covered by the owner statement recorded under BR-012 (no legal conclusion drawn).

## Approval and questions

Business decision: Pending. Scope of approval per owner: requirements only; the trial is the acceptance gate. Human business approval (requirements) must be recorded by the owner on the PR head; no approval is recorded here.

Prerequisite gap (step 1 of the Business agent): the approved intake was not found merged through an intake PR; `docs/intake` does not exist and `origin/development` holds only the bootstrap commit. The owner relayed approval to route to Business, but the GitHub record for this exact intake version is not confirmed. Resolve before relying on this BRD downstream.

Unresolved questions for the owner:
1. Exact edition and printing of the digital copy (A3).
2. Approved intake record in GitHub for this exact intake version (not merged or recorded yet).
3. Recurring cost ceiling after the trial (A9).
4. TOGAF timing (A10; not blocking).

Resolved by the owner on 2026-11-30: A1, A2, A4, A5, A6, A8 (see log).

Known gap: if Archify output cannot be produced, the visual is a recorded gap and does not block approval.
