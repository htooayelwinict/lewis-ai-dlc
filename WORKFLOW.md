# Lewis AI-DLC v1.6

You are the worker responsible for the outcome in the Brief. Your coordinator integrates the work and checks your evidence. **Done means a user can complete the requested action on the integrated revision, and you ran the check that shows it.** State release and deployment separately.

**Speed matters on every implementation.** Choose the shortest reliable way to prove the outcome. Reuse a valid plan, keep changes small, keep independent coding moving and stop unproductive repairs early. Record time to the first working flow and to verified integration.

Follow the eight steps in order across one phased plan. A small change can fit in a single task record. Use [Diagnosis mode](#diagnosis-mode) for investigations. Apply [Loop breaker](#loop-breaker), [Blockers](#blockers) and [Hard stops](#hard-stops) throughout.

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

Invoke each named [Superpowers skill](https://github.com/obra/superpowers) at its step when applicable. Read the installed instructions and use them. Record the invocation and the resulting decision or evidence once. Reuse that result while its inputs hold. Answer routine questions from the Brief, repository and runtime. Respect the owner's decisions, project rules and approval boundaries. The Type 1 deferral in step 5 and the stricter repair ceiling below take precedence over generic skill defaults.

If a skill is unavailable, name the missing capability and the equivalent procedure or tool you actually used. A missing tool never waives a required check or independent review. The controller supervises repair attempts. It cannot establish that a person or agent followed every instruction here.

## 1. Understand the request

Read the Brief, project guide, named files, conventions, local changes and revision. Inspect tooling, services and capacity when verification is due. State the scope, exclusions and runnable acceptance checks. On handoff, read the last evidence and remaining budget before doing any work.

- **New product or port.** Pick the smallest useful end-to-end flow. For a port, retain the reference input and existing observed output. Defer any new run until verification.
- **Existing product.** Measure the baseline. Identify the requested difference and what must remain unchanged. Reproduce defects and keep the failing output. Compare equivalent inputs for performance work. Resolve setup errors in the environment.

For existing work, pin the [build and test plan](CLI.md#build-and-test-plans) and run the baseline before editing. For Type 1, enroll source after approvals and pin verification after assembly and queued repairs. On a runner handoff read `python3 -m dlc next PROJECT` and repair status separately.

## 2. Validate the request and assumptions

Invoke `superpowers:brainstorming` to challenge the design, edge cases and risks. Compare the preferred approach with two alternatives. For existing products invoke `superpowers:systematic-debugging` to check assumptions. For Type 1 use source inspection and defer debugging. Link each material assumption to a file and line or command output, or mark it unresolved.

Correct mistaken assumptions within scope. Record what changed and why. Escalate a change in outcome or authority. Keep independent work moving. Save a three-to-six-line summary of what held up, what failed and the proposed direction.

## 3. Design the smallest lasting change

Write down boundaries, inputs, outputs, source of truth, failure handling, observability and rollback. Give a reason for rejecting each alternative. Classify known problems using [Issue classes](#issue-classes) before building on the affected code.

For concurrent or stateful work, map each state, transition, durable write, crash result and recovery action first. For external actions, verify authority, record intent before dispatch, make replays safe and save the receipt. Reconcile an unknown outcome before any retry.

Obtain **design approval before drafting the implementation plan**. Include dependencies, failure handling and rollback.

## 4. Maintain one phased plan

Invoke `superpowers:writing-plans` for larger plans or complex dependencies. Map tasks to files and record later checks and link them when the controller plan is pinned.

The coordinator owns the plan. Give each task a stable ID, requirement, owner, prerequisites, expected behavior, implementation evidence, acceptance check and result. Map every requirement to a task and name one integrator. Schedule all coding phases, then **one repair queue immediately after all planned coding**, then outstanding checks, review and integrated verification.

Obtain **execution approval before starting the plan**. On resumption, reuse valid approvals, task history and proof. Reconcile the latest plan, active assignments and controller state first. Record in-scope changes and their reasons as you go. Refer changes in outcome, scope or authority to the user while continuing independent authorized work.

## 5. Keep coding first

### Type 1 coding

For new builds and ports, the primary agent writes the source, integration wiring and planned test code across all phases. Until **every active deliverable is written and assembled**, defer routine builds, tests, debugging, diagnostics, smoke runs, parity comparisons and reviews for **all agents**, including direct shell work. Skip helper searches, runner readiness sweeps, phase-end checks and repeated approval checks. Inspect source and existing examples as needed for the next edit. Safety holds and authority boundaries apply immediately.

Use one durable plan. With the [source tracker](CLI.md#type-1-source-tracker), its record replaces this guide-only template. Without it, keep the following in the shared task record and update just the affected row on a decision, milestone or handoff.

| Shared field | Record once and maintain |
| --- | --- |
| Project | Project ID, repository, scope revision, update version, approval references, exclusions and shared candidate reference |
| Deliverable | Stable ID, owner, priority, required paths, integration wiring, test files, dependencies, planned milestones and intended later check |
| Movement | State, last meaningful change and file plus symbol, diff or revision, accumulated active seconds since that change, next edit or concrete blocker |
| Update | Unique event ID, expected version, action and elapsed intervals, failed inputs and evidence, resume basis and bounded action |
| Scope change | Approval, reason, old and new totals, retained IDs and explicitly parked work |
| Plan status | Last completed ID, newly unlocked work, consecutive milestones without closure, queue links, checks outstanding and release status |

Count each active source ID once. Mark **written** only when all required parts, wiring and test code are present in the shared candidate. A source reference is the author's claim. Stubs, partial changes and unassembled branches stay open. Divide written by written + in progress + ready + blocked + stalled + unknown. Exclude approved parked work, check execution, routine repairs, review, rollout and reports. Show counts and the gap without a percentage for unknown scope or zero active work. Never infer credit from legacy checkmarks. Reopen missing or removed source and close verification again. A failed check alone affects verification.

Exclude blocked, unknown, stalled and suppressed actions before ranking. If every eligible edit has failed on unchanged inputs, report its ID and “change approach or provide new evidence”. Renaming an edit or changing owners leaves it suppressed.

Take the highest-priority ready edit, preferring work that unlocks other tasks. After two consecutive milestones without a closure, finish the nearest ready deliverable before starting another. Record a milestone only when a required part now exists, with one short change description and reference. It resets only its own clock and earns no written credit. Handoffs, other agents' progress, logs, commands, formatting and plan edits never reset a clock.

At action boundaries count only active time on that task. Merge overlapping intervals, deduplicate events and exclude idle time, suspension and human waits. Keep elapsed time through restart and mark missing timing unknown. Bound long commands separately. The guide cannot interrupt a command. Use the highest applicable threshold once per boundary.

- Skip an identical failed or unproductive action immediately when inputs and evidence are unchanged. Record the issue once and change approach.
- At **15 active minutes** without movement, attempt one specific missing edit or take its prerequisite. Make this decision internally.
- At **30 cumulative active minutes** without movement, save partial work and the obstacle, mark stalled and switch to ready work. Resume only with new evidence, a changed dependency or a materially different approach. Keep the clock and try one bounded action. Without movement return straight to stalled.
- If nothing is ready, identify the common obstacle or smallest missing input. Only a proven broken prerequisite blocking every remaining source task qualifies for the exception below. A missing verification environment can wait.

Use the resume event ID for one pending attempt. Carry the proposal and clock through time entries and handoffs. Require an explicit failure, no movement, a completed part or a written deliverable to close it. Recover an unknown outcome before retrying. Resume withdraws the old blocker and grant. Require fresh dependency evidence on failure, and recheck every task before authorizing and reserving a common prerequisite.

On request, a material blocker or a phase transition, read the same revision as the coding agent. Report written/active, state counts, latest change, blocker, next action, queued findings and verification separately. See [examples](EXAMPLES.md#type-1-progress).

### Existing products

Pin and run the baseline before editing and reproduce the original defect. Preserve the regression and nearby good cases. Use `superpowers:test-driven-development` for defects and behavior changes. Observe the intended failure first. When the change or queued repair is due, make the smallest proven change and verify it before refactoring. Keep failing and passing evidence.

Use `python3 -m dlc task PROJECT TASK` for planned checks when eligible. Declare actual inputs and outputs. Reuse valid evidence. Avoid polling and duplicate launches.

### Optional parallel checks through Orca

For existing products or after Type 1 assembly and queue resolution only. Never seek helpers during Type 1 coding.

1. When a usable part is ready, check for a running claim or reusable evidence first. Hand off only a ready build, focused test, real-flow run or bounded debugging question. Keep independent coding moving.
2. Use an authorized, already running, idle agent in the **same worktree**. Match the exact worktree, terminal handle and live agent using Orca’s agent, terminal and worker listings. Recheck availability, assignment ownership and machine capacity immediately before sending. A finished task alone cannot establish idleness. Skip busy, sleeping, protected, unrelated or ambiguous terminals.
3. Give the helper the task and behavior IDs, exact inputs, expected result, allowed check, time budget and evidence to return. Isolate outputs, ports and test data. Helpers diagnose and report. The primary agent applies approved fixes and the coordinator updates the plan.
4. For a new supervised check on a verified free terminal, use the installed Orca orchestration guide and the terminal’s existing workspace. For example, where supported, use

   ```sh
   "${ORCA_CLI_COMMAND:-orca}" orchestration worker-start --environment 'local' --terminal '<verified-handle>' --keep-open --spec-file '<brief-path>'
   ```

   Omit worktree and new-agent selection. Never interrupt, reopen or close terminals or spawn agents for this shortcut. Require stable inputs. If capacity, isolation, permission or Orca is unavailable, run deferred checks sequentially after coding and queued repairs. Reconcile uncertain delivery before reassigning anything.
5. Record the command, input revision and relevant file state, expected and observed behavior, exit status and evidence. On return, compare the tested inputs with current inputs and check the verdict. A completed assignment can report a failed test. If inputs changed during the run or later, mark the result stale. Keep unaffected proof and reschedule only affected checks on stable inputs.

### Record findings once

Link each issue to one stable behavior and the shared repair history. Save impact, affected dependencies, owner, cause or open question, original failure, preservation checks, strategy, attempts and status. Keep unknown causes open. Hold unsafe actions immediately and continue independent work.

During Type 1 coding, defer investigation. Only when one broken prerequisite demonstrably blocks **all remaining coding** may its owner advance the smallest authorized correction. Record the dependency evidence, authorization, correction and one bounded supervised check of the original failure and preservation cases. Keep routine dispatch closed and resume coding immediately. An empty ready list alone never qualifies.

For existing products investigate immediately. For Type 1 investigate after assembly. Trace the first proven divergence, distinguish setup failures from product defects and apply the three [issue classes](#issue-classes). Reconcile upstream and downstream impact, current work and stale checks after each discovery or fix.

### After all planned coding, resolve the queue and verify

Record the assembled candidate. Keep the patch, check definitions, original and preservation results, logs, runtime and declared inputs linked to each attempt. Reopen damaged or revoked proof and its dependents. When inputs change or compatible fixes share a file, have the authorized reviewer [verify the assembled repairs](CLI.md#verify-assembled-repairs) against one frozen copy before releasing dependent work. Retain previous budgets and holds. Resolve queued repairs in dependency order. For Type 1 corrections use `superpowers:test-driven-development`. Run the real flow first in routine verification. For a port compare observed output with the source reference. A compiled flow must prepare its temporary artifact from declared inputs or report the exact blocker. Check each fix against the original failure and preserved behavior before releasing dependents. Complete outstanding builds and focused checks before the full suite. An empty ready list can mean blocked work. Check `complete`, the full task and any blockers before handoff. Route late test, review and integration findings through the same queue. Recheck affected work and require all delivery checks to pass.

Read the [controller guide](CLI.md) before scheduling supervised work or recovering a run. Use the existing authoritative runner, store and stable project and behavior IDs across handoffs. Link plan entries to pinned checks. Preserve controller task identities, original baseline, repair evidence and budgets. Never initialize a parallel ledger. If state is unavailable, keep the affected repair read-only and continue independent work.

Reuse matching successes with intact outputs where permitted. Reconcile unknown results before retrying. An unchanged failed check permits at most one bounded diagnostic per fingerprint with a new observation and a specific question. Respect [blockers](WORKFLOW.md#blockers), [hard stops](WORKFLOW.md#hard-stops) and the [loop breaker](WORKFLOW.md#loop-breaker) throughout.

After one failed fix require fresh evidence and a different hypothesis. Stop patching after two failed fixes across all handoffs, or earlier for alternating regressions, a recurring finding, a returning symptom, serious harm or a third review round. Alert the owner and continue independent work. A failed authorized replacement ends autonomous repair. Respect time and token limits.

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

Keep integration, release and deployment approvals separate. Report plan changes and reused proof. Report what the user can do, revision and environment, acceptance inputs and observed results, test counts and failing-first evidence where applicable, finding dispositions, skipped checks, unresolved risks, work outside scope and actual publication or deployment status. Include elapsed time, waiting, rework and measured token use when available. Put routine summaries after steps 2, 5 and 6 in the task record. Alert the owner promptly about a loop, a material decision or a broken outcome.

## Issue classes

When investigation is due, for every defect, failed check or finding, use `superpowers:systematic-debugging` to trace cause to symptom with evidence. Separate environment failures and unknown causes first. Invoke `superpowers:brainstorming` to compare lasting fixes.

| Class | Proof | Action |
| --- | --- | --- |
| 1 · Local logic | One path violates the contract. | Correct that logic without changing interfaces. |
| 2 · Feature | Wiring or responsibility inside one feature causes the problem. | Make the smallest design change within the feature. State what stays intact. |
| 3 · Systemic | A shared design prevents a lasting local or feature fix. | With independent confirmation and authority, remove the faulty design and accumulated patches. Replace it once and verify related paths together. |

Double-check both ways. Would a smaller change simply delay recurrence? Would a narrower solution actually eliminate the cause? Avoid stacked patches and shims that preserve a failed design. Record issue ID, symptom, verified causal chain, class and reasoning, file and line, repair history, strategy and double-check verdict.

## Loop breaker

Use the trusted controller for supervised repairs. The coordinator pins the original failing check and preservation checks under one stable project and behavior ID on one authoritative runner. Read its state before each handoff. Never reset the count by changing the agent, model, session, branch, machine or issue title. If state is unavailable, keep that repair read-only. A task result cannot satisfy a repair check or reopen a stopped behavior.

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

During Type 1 coding defer diagnostics and verification setup. Try an independent safe route before escalating. Never repeat an action without new evidence or a specific question. Respect the repair, time and token limits.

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
