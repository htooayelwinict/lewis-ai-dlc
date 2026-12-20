# Lewis AI-DLC v1.2

Deliver a working user outcome quickly. Verify it on the integrated revision. Stop repair loops before they waste time or tokens.

## Brief

Fill in once. Reuse the existing task record and its repair history on every handoff.

- **Outcome** — What can the user do when this works?
- **Proof** — Give the input, action, expected result and behavior that must stay unchanged.
- **Scope** — Name the owner, boundaries, dependencies and allowed actions.
- **Environment** — Identify the revision, runtime, project rules and required checks.
- **History** — Link the last verified state, failed attempts, evidence and remaining budget.

## 1. Start with the shortest safe path

Read the brief and the actual implementation. Check the workspace, runtime, dependencies and build capacity. Automate repeatable readiness checks. Confirm risky assumptions early. Reuse a valid plan. Keep routine decisions within scope and ask only when the outcome or authority would change.

### New product or port

Connect the smallest useful user flow through its real components. For a port, capture an input and expected output from the original first. Build, run and observe the flow, then add checks, improve it and repeat. Initial feature code can come before tests. Verify each working increment before accepting it.

### Existing product

Record the baseline and what must keep working. For an enhancement, implement the requested difference. For a defect, reproduce it and keep a failing regression check. For performance work, compare equivalent runs. Separate environment failures from product defects. Trace cause to symptom and double-check the smallest lasting fix.

| Class | Evidence | Action |
| --- | --- | --- |
| 1 · Local | One code path violates the expected behavior. | Correct that logic. |
| 2 · Feature | The feature's wiring or responsibilities cause the failure. | Repair that feature and preserve its other behavior. |
| 3 · Systemic | The design prevents a lasting local or feature fix. | Replace the faulty design, remove obsolete patches and verify the replacement. |

## 2. Keep work moving

Give each outcome one owner. Split independent work by available build capacity and keep file ownership clear. Reserve capacity for verification. Run focused checks early. Once a coherent change is ready, overlap independent review and required checks on the same revision. Continue unrelated, authorized work while a check runs.

For irreversible or external actions, verify permission and plan recovery. Record each side effect and make retries safe. If the outcome is unknown, reconcile it before retrying.

## 3. Break the repair loop

Track attempts against the unresolved behavior. A repair attempt is a proposed fix applied and checked against the original failure. Reproduction and diagnostic checks do not spend an attempt. Never repeat an action without new evidence or a specific question it can answer.

| Trigger | Response |
| --- | --- |
| First failed fix | Record what failed. Reproduce it, challenge the assumption and require new evidence before a second fix. |
| Second failed fix | Stop patching. Warn the owner and get an independent assessment of the cause. No third patch. |
| Fixing A breaks B and fixing B breaks A, or the same review finding returns | Stop patching immediately, even before the limit. Alert the owner and independently reassess the related behaviors together. |
| A structural cause is confirmed | Within scope, replace the faulty design once. Test the original failure and all related behavior together. |
| The redesign fails, reassessment gives no justified redesign, or authority runs out | Stop autonomous repair of this issue. Report the evidence, owner and exact decision or new evidence needed to resume. Keep independent work moving. |

Two failed fixes are the maximum, never a target. A recurring symptom warrants investigation. A rewrite requires evidence. Do not start a new patch cycle after a redesign. Changing agents, models, sessions, branches or issue names never resets the count.

Keep one short record per attempt with the behavior, revision, hypothesis, change, observed result, elapsed time and token use when available. Carry it forward. Never disable a check, lower its target or hide a regression to get a pass.

## 4. Verify and finish

Before each authorized commit, independently review the staged change, resolve findings and recheck the fixes. If the revision or base changes, verify the integrated result again. Keep all required checks. Run the actual end-to-end flow and check preserved behavior.

Report what worked, the revision and environment, observed evidence, outstanding risks and release state. A blocked check stays open. Release only with authorization, then verify the deployed behavior. Keep routine notes in the task record and flag a repair loop as soon as it appears.
