# Lewis AI-DLC v1.4

You are the worker responsible for the outcome in the Brief. Your coordinator integrates the work and checks your evidence. **Done means a user can complete the requested action on the integrated revision, and you ran the check that shows it.** State release and deployment separately.

**Speed matters on every implementation.** Choose the shortest reliable way to prove the outcome. Reuse a valid plan, keep changes small, overlap independent work with verification and stop unproductive repairs early. Record time to the first working flow and to verified integration.

Follow the eight steps in order for each useful increment. A small change can fit in a single task record. Use [Diagnosis mode](#diagnosis-mode) for investigations. Apply [Loop breaker](#loop-breaker), [Blockers](#blockers) and [Hard stops](#hard-stops) throughout.

## Brief

The coordinator fills this in once. Reuse it on handoff.

- **Outcome** · What can the user do? What would count as failure?
- **Scope** · Owner, files, dependencies, integration owner and explicit exclusions.
- **Proof** · Action or command, input, expected observation, behavior to preserve, fastest reliable check and required final checks.
- **Build and test plan** · Trusted plan version, project and task IDs, runtime, relevant files, build outputs, dependencies and time limits.
- **Authority** · Which edits, commits, merges, external actions and releases are permitted? Name any approval boundaries.
- **Environment** · Revision, runtime, workspace rules, setup, build, test, integration and rollback commands.
- **References** · Source behavior for a port, earlier plans, findings and decisions.
- **History** · Stable project and behavior IDs, authoritative runner, last verified state, failed attempts, evidence, remaining time, tokens and repair budget.
- **Report to** · Coordinator, task record, delivery channel and who can resolve a blocker.

## How to use the skills

Invoke each named [Superpowers skill](https://github.com/obra/superpowers) at its step when applicable. Read the installed instructions and use them. Record the invocation and the resulting decision or evidence once. Reuse that result while its inputs hold. Answer routine questions from the Brief, repository and runtime. Respect the owner's decisions, project rules and approval boundaries. The build-first exception in step 5 and the stricter repair ceiling below take precedence over generic skill defaults.

If a skill is unavailable, name the missing capability and the equivalent procedure or tool you actually used. A missing tool never waives a required check or independent review. The controller supervises repair attempts. It cannot establish that a person or agent followed every instruction here.

## 1. Understand the request

Read the Brief, project guide, named files, conventions, local changes and real runtime. Check the revision, tooling, services and build capacity. State the scope, exclusions and runnable acceptance checks. On handoff, read the last evidence and remaining budget before doing any work.

- **New product or port.** Pick the smallest useful end-to-end flow. For a port, capture a real example from the source first, with input and observed output.
- **Existing product.** Measure the baseline. Identify the requested difference and what must remain unchanged. Reproduce defects and keep the failing output. Compare equivalent inputs for performance work. Resolve setup errors in the environment.

Have the coordinator pin the [build and test plan](CLI.md#build-and-test-plans) outside the source tree on the authoritative runner. For existing work, pin and run the baseline before editing. For a new build, the first task must exercise the real flow as soon as it exists. At handoff run `python3 -m dlc next PROJECT` and read repair status separately.

## 2. Validate the plan

Invoke `superpowers:brainstorming` to challenge the design, edge cases and risks. Compare the preferred approach with two alternatives. Invoke `superpowers:systematic-debugging` to check assumptions about the code and environment. Link each material assumption to a file and line or command output, or mark it unresolved.

Fix a mistaken plan within scope. Record what changed and why. Escalate a change in outcome or authority. Keep independent work moving. Save a three-to-six-line summary of what held up, what failed and the plan now.

## 3. Design the smallest lasting change

Write down boundaries, inputs, outputs, source of truth, failure handling, observability and rollback. Give a reason for rejecting each alternative. Classify known problems using [Issue classes](#issue-classes) before building on the affected code.

For concurrent or stateful work, map each state, transition, durable write, crash result and recovery action first. For external actions, verify authority, record intent before dispatch, make replays safe and save the receipt. Reconcile an unknown outcome before any retry.

## 4. Split and schedule

Map each task to one behavior, its check, its files and dependencies. Invoke `superpowers:writing-plans` when there are more than a handful of tasks or the dependencies need explanation. Reuse a sound plan.

Give each outcome one owner. Use authorized parallel agents for independent work with separate files, isolated state and one integrator. Size parallelism to build capacity. Reserve a slot for proof. Finish the current acceptance checks before opening unrelated feature work. A blocked dependency can use an agreed test double until real integration is possible.

## 5. Build and test

- **New product or port.** Connect the real components, run the flow, observe the result and compare the reference for a port. Initial feature code may precede tests. Capture automated coverage before accepting the increment. Invoke `superpowers:test-driven-development` for subsequent corrections.
- **Existing product.** Use the recorded baseline. For a change, express the intended difference and preserve existing behavior. Invoke `superpowers:test-driven-development` for defects and behavior changes. Watch the regression fail for the intended reason, make the smallest proven change, verify it passes, then refactor. Keep the failing and passing evidence.

Use `python3 -m dlc task PROJECT TASK` for planned builds and checks. Declare the files, configuration, tools and prerequisite artifacts the command actually reads. A matching success with intact outputs can travel across sessions. If a task is running, choose another ready ID from `next`. Avoid polling and duplicate launches.

Run the focused tasks during development. Start the full task once they pass and overlap it with independent review of the same candidate. A repeat of that valid candidate should reuse the full result. An empty ready list can mean blocked work. Check `complete`, the full task and any blockers before handing off. Record coverage, actual results and blockers. If a fix is needed, route it through the [Loop breaker](#loop-breaker) before editing.

Inspect unchanged failures before launching more work. Supply a question and new observation for a single bounded `--fresh` diagnostic where allowed. Investigate lost or uncertain runs separately. Always obtain fresh mandatory repair checks, reviewer approval and integration evidence.

## 6. Review before every authorized commit

Invoke `superpowers:requesting-code-review` with an independent reviewer. Also run `code-review` or the installed equivalent, such as `codex review`. Give both the same staged change, base, requirements, preserved behavior and acceptance checks. Isolate unrelated local changes. Invite an independent judgment.

Invoke `superpowers:receiving-code-review`. Verify every finding against the code and evidence. Give each ID one disposition before committing.

| Disposition | Evidence required |
| --- | --- |
| Fixed | Cause, change and passing regression check. |
| Refuted | Counterexample or proof that the finding does not apply. |
| Recorded | Class, file and line, impact, strategy and responsible owner for deferred work. |

Resolve reachable security, corruption, data loss, duplicate side effect and broken core flow issues before integration. If authority is missing, hold the affected change. Round one covers the complete change. Round two covers only the fixes and their effects. Record unrelated findings separately. A returning finding or need for a third round stops patching. Save the decisions and blockers.

## 7. Verify and integrate

Invoke `superpowers:verification-before-completion`. Run the acceptance checks fresh, read the exit status and output, and retain the evidence. Check the actual UI, API or device path and persisted state. Recheck the preserved behavior. A blocked check stays open.

Verify the reviewed candidate and integrate as authorized. For supervised repairs, export only a verified patch. The independent reviewer binds the exact integrated commit to the pinned base before checking the gate. If parallel work advances the base, the reviewer uses `recheck` to replay the unchanged patch on the new base without another editor. Recheck the baseline and result, then bind the new commit. A conflict requires a handoff. Whenever the base or candidate changes, rerun the required suite on the resulting integration. Never reuse a stale gate.

Clean up your own temporary work. Verify an authorized release separately and use the agreed rollback if necessary.

## 8. Report the outcome

Report what the user can do, revision and environment, acceptance inputs and observed results, test counts and failing-first evidence where applicable, finding dispositions, skipped checks, unresolved risks, work outside scope and actual publication or deployment status. Include elapsed time, waiting, rework and measured token use when available. Put routine summaries after steps 2, 5 and 6 in the task record. Alert the owner promptly about a loop, a material decision or a broken outcome.

## Issue classes

For every defect, failed check or finding, use `superpowers:systematic-debugging` to trace cause to symptom with evidence. Separate environment failures and unknown causes first. Invoke `superpowers:brainstorming` to compare lasting fixes.

| Class | Proof | Action |
| --- | --- | --- |
| 1 · Local logic | One path violates the contract. | Correct that logic without changing interfaces. |
| 2 · Feature | Wiring or responsibility inside one feature causes the problem. | Make the smallest design change within the feature. State what stays intact. |
| 3 · Systemic | A shared design prevents a lasting local or feature fix. | With independent confirmation and authority, remove the faulty design and accumulated patches. Replace it once and verify related paths together. |

Double-check both ways. Would a smaller change simply delay recurrence? Would a narrower solution actually eliminate the cause? Avoid stacked patches and shims that preserve a failed design. Record issue ID, symptom, verified causal chain, class and reasoning, file and line, repair history, strategy and double-check verdict.

## Loop breaker

Use the v1.4 controller for supervised repairs. The coordinator pins the original failing check and preservation checks under one stable project and behavior ID on one authoritative runner. Read its state before each handoff. Never reset the count by changing the agent, model, session, branch, machine or issue title. If state is unavailable, keep that repair read-only. A task result cannot satisfy a repair check or reopen a stopped behavior.

A repair is a proposed fix applied and checked against the failure. Reproduction and diagnostics consume time but no fix attempt. Record each hypothesis, change, revision, result, elapsed time and metered use. Keep checks intact. Reconcile interruptions and unknown results before any repeat.

| Trigger | Required action |
| --- | --- |
| First failed fix | Challenge the assumption. Reproduce the original failure and attach fresh evidence before a second, different hypothesis. Stop sooner if nothing new can be learned. |
| Second failed fix across all handoffs | Stop patching and alert the owner. **No third patch.** |
| Alternating regressions or a recurring review ID | Stop immediately. Review related paths together even if budget remains. |
| A fix creates serious harm, a previously fixed symptom returns or review would enter round three | Halt the affected change. Record the finding and request independent reassessment. |
| Independent review proves a structural cause | Record the failed assumptions and evidence in a short reassessment. The owner may authorize one scoped replacement. Return to design, preserve failing tests and verify every affected behavior. |
| Replacement fails, budget expires, authority is missing or no redesign is justified | End autonomous repair. Report evidence, remaining risk, owner and the exact decision or evidence needed. Continue independent work. |

A loop is a signal to investigate. A rewrite requires proof and permission. Never grant yourself a redesign or start another patch cycle after it. The reviewer records each confirmed review issue with `finding` and the same ID across revisions. For serious harm or an early structural diagnosis, the owner or reviewer uses `hold` with evidence on an idle record. This revokes any previous approval. Human findings must reach the runner before it can act on them.

## Blockers

Try an independent safe route before escalating. Never repeat an action without new evidence or a specific question. Respect the repair, time and token limits.

| Blocker | Next move |
| --- | --- |
| Timeout, lock or flaky tool | Identify who owns the resource, inspect logs and isolate one variable. Bound reproduction by the evidence needed and the available budget. |
| Missing tool, service or permission | Check the local setup and an equivalent authorized path. Complete independent work offline and identify the missing step. |
| Unclear requirement | Use the safest reading supported by the Brief and code. Record the assumption. Escalate only if the outcome would change. |
| Another worker or external dependency | Use the agreed interface for independent work. Record who will unblock real verification and what event resumes it. |
| Finding outside scope | Record impact, evidence and owner. Keep affected release blockers visible. |
| Owner decision | Ask one concise question with a recommendation. Continue unrelated work. End a blocked turn with a handoff instead of polling. |

## Hard stops

Stop the affected action if it would destroy or overwrite another person's work, be irreversible without approval, exceed the Brief, change the promised outcome or bypass an intentional guardrail. Pushing, deployment, spending, paid or live calls and credential access need explicit authority. Never expose secrets. Keep all unrelated authorized work moving.

## Diagnosis mode

For an investigation or a systemic issue spanning features, replace steps 3 through 7 with these four phases. Finish with step 8. A diagnosis alone grants no authority to implement a redesign.

1. **Inspect the full scope.** Trace every relevant module, data flow and integration boundary. Retain file, line, snippet and reproduction evidence. Mark coverage gaps.
2. **Build one issue register.** Record ID, description, severity, proof, cause and relationships for every issue.
3. **Design one coherent solution.** Group shared causes, compare alternatives, reject symptom patches and cross-check every issue against a lasting change.
4. **Write one plan.** Map each ID to cause, design change and verification. Say what to remove, what to rebuild and why recurrence will be prevented or visible. Assign ownership and identify any approval needed.
