# Lewis AI-DLC v1.8 · Worked examples

These fictional examples show how to apply the [agent template](WORKFLOW.md). The expected outcomes are acceptance criteria. The [controller reference](CLI.md) covers supervised runs.

In both paths, agree on the design before writing the phased plan and obtain execution approval before starting it.

## New product · Save and reopen a draft

| Brief | Example |
| --- | --- |
| Outcome | A writer can save a draft, close the app and resume editing later. |
| Proof | Save “Train leaves at 8”, restart the app and reopen the draft. The exact text appears once and can be edited. |
| Scope | One owner connects the editor to local storage. Cloud sync and deployment are outside scope. |
| Authority | Edit and test the local feature. Obtain review before committing. |
| Environment | Run the app in a fresh test profile. Record the revision and the startup and verification commands. |
| References | Use the agreed draft behavior. For a port, keep the original app's saved text and reopen sequence. |
| History | New flow. No failed repairs. |
| Report to | Give the integrator a link to the task record with the restart result and outstanding checks. |

Connect the editor, save operation and storage before polishing the toolbar. Write restart coverage along with the editor. Finish and assemble all planned coding and resolve the queue. Then run the flow, restart to rule out an in-memory result and finish focused checks and the full suite. Obtain both reviews on the same staged change.

Run `python3 -B -m tests.speed_demo` from the controller checkout. The first task saves a draft and reads it in a fresh process. A build compiles the app. A focused check exercises that artifact, then the full task tries multiple drafts. The second pass counts actual task starts in a separate log. Expect four starts followed by zero.

**Port variant.** Save the same draft in the original app and compare the reopened text in the target app. Keep the original result as the reference.

## Existing product · Stop a duplicate-save loop

**Baseline.** A quick double click creates two drafts. A single click creates one. A user must still be able to save two separate edits, even in quick succession.

| Record | Evidence | Decision |
| --- | --- | --- |
| Reproduction | Two identical records appear after a double click. | Save this as a failing check and retain the separate-edits check. |
| Failed fix 1 | A time delay suppresses duplicates but drops a legitimate second edit. | The fix failed. Timing alone cannot identify a save. |
| Handoff | A trace shows that the second edit arrived after the first save finished, while the delay still blocked input. The next agent receives the trace, both checks and the revision. | One fix has failed. One attempt remains. |
| Failed fix 2 | Unlocking the button when the first save finishes restores valid edits but brings back duplicates when the save finishes between clicks. | Stop immediately. Both the two-failure limit and the alternating regression apply. |
| Independent diagnosis | A trace shows a retry and a second user edit reach storage without anything to distinguish them. Every caller has the same problem. | A reviewer confirms that a button change cannot solve the shared design flaw. |
| Replacement | If authorized, identify each save by draft and edit version. Two clicks or a retry for the same edit reuse the identity. A new edit gets a new version. Enforce uniqueness in storage. | Verify one record per edit, separate edits, retry after a lost response and a normal save. |

If the replacement fails, leave the issue open. Report the failing input, observed state, revision, remaining risk and decision needed. Do not repeat the external action to see what happens.

### Tracking a reopened task

A private log records `chg1` for T04, adding a chat route in `cli.rs` because named chat reached the coding prompt. The agent appends Linux results and keeps macOS pending. T09 adds a service route to the same parser under `chg2`. When another session reopens T04, it compares the current parser and staged index against both entries. An unrecorded deletion requires a new entry. A reversal links to the edit it undoes.

### Choosing a recovery strategy

If the draft store already supplies stable revisions and the defect is confined to `drafts.py`, compare checking draft plus revision with adding a receipt store. The former preserves the existing contract and avoids migration. Under prior approval for that file, a separate reviewer validates the cause, trade-offs and rollback. Run one replacement with both checks. Append the lesson that timing cannot distinguish a retry from a new revision, linked to the result. If identity must instead change across all callers, take that system-wide decision to the owner.

### From skill to evidence

1. Use `superpowers:brainstorming` to compare a time delay, a button lock and a stable edit identity. Use `superpowers:systematic-debugging` to trace the retry through storage. Both clicks reach the same write, but a separate edit also looks like a retry.
2. Keep the tasks in the Brief for a small local change. Invoke `superpowers:writing-plans` if the change spans clients, storage and a migration with separate owners. Define the version contract first.
3. Use `superpowers:test-driven-development` to capture the duplicate and preserve two legitimate edits. The [CLI walkthrough](CLI.md) exercises a small, deterministic version of these checks.
4. Use `superpowers:requesting-code-review` and `code-review` on the candidate. With `superpowers:receiving-code-review`, check a reviewer's claim that a different draft with the same version could be dropped. The preservation check must retain both drafts.
5. Use `superpowers:verification-before-completion` to confirm the integrated result. For a real app, replay a lost acknowledgement and reopen both drafts. The small controller fixture alone cannot prove persistence in that app.

## Handoff during an existing change

Try `python3 -B -m tests.speed_demo --existing`. The runner pins and measures the original source before the fixture changes its storage filename. The next worker keeps the original baseline, along with any still-valid build and check results. Renaming a baseline input after that measurement does not prevent the coordinator from revising a later focused task.

For a larger plan, imagine two focused checks named `storage` and `display`. With eligible idle Orca agents and isolated outputs, these can overlap on stable inputs. Otherwise run them sequentially after coding and repairs. If the storage input changes during execution, inspect the stale run. A genuinely new input has its own identity. Restoring the exact earlier bytes permits one documented diagnostic on that identity. If the supervisor was lost, investigate the unknown outcome first. The full task stays blocked until both focused checks pass.

## Preserving a postal code

An address form drops the leading zero from `02139`. The lead owns the edit form and wants a read-only trace of import and export at revision R. After [discovery](CLI.md#tool-discovery), the lead chooses [one route](WORKFLOW.md#delegating-independent-work).

- With Orca IDE, ask Orca to assign the trace once in the target workspace. Ask for the file and line where each path converts the postal code, with no edits.
- Without usable Orca, give the same question to one permitted native helper. If none is available, ask a documented one-shot CLI only with explicit approval to invoke it and share the relevant code. Otherwise trace both paths directly.

If the request times out, check the original channel before reassigning it. On the final revision, save and reopen the address, import a record and inspect an export. All three must preserve `02139` exactly. Record the result in the existing checks and journal.

## Quick checks for the person coordinating

- A repeated review finding after the first fix triggers immediate reassessment, even with one attempt left.
- A test runner that also times out on the unchanged baseline needs environment diagnosis. That result alone cannot justify a product rewrite.
- A new model, session, branch or issue title inherits the same unresolved behavior and repair history.
- A changed integration base needs fresh verification. Preserve the earlier evidence for comparison.

## Five scheduling decisions

| Situation | Coordinator decision |
| --- | --- |
| Storage fails during phase one and the final review later finds a display defect. | Record the impact now and trace the cause after Type 1 assembly. Keep independent display and test coding moving through the last phase. Resolve storage in the single queue, then reopen that queue for the review finding. Reconcile dependencies and rerun affected checks before delivery. |
| The only terminal has finished a job but its live assignment is unclear. | Leave it untouched. Keep coding and run routine checks sequentially after the queue. |
| Two reports describe the same dropped draft and a build used a changed schema. | Link both reports to the same behavior and history. Invalidate the build and dependent evidence, retain unrelated proof and check live claims before rescheduling on stable inputs. |
| A broken schema blocks the editor but toolbar work remains. | Finish the toolbar first. Only if every remaining coding task is blocked, document why and advance just the authorized schema prerequisite. Verify the failure and preserved cases, reconcile the plan and resume coding. |
| A successor inherits a failed fix and an interrupted task. | Recover the original record and investigate the unknown result without replaying it. Require fresh evidence and a different hypothesis for a second fix. Stop after its failure or any earlier loop trigger. |

## Type 1 progress

- **Stalled Gmail integration.** Wiring the Gmail search handler to the SDK is a planned milestone. Save `gmail.py#search` and reset only that task's clock. Fifteen active minutes later, try mapping one missing attachment field. At 30 cumulative minutes without movement, save the partial handler and the missing response format. Mark stalled and switch to independent CLI argument handling. A handoff keeps the clock. A new payload example permits one bounded edit.
- **Status on handoff.** Coding 14/21 written (67%) · 1 in progress · 4 ready · 1 stalled · 1 blocked. Gmail search wired. Attachments await response format. Continuing CLI arguments. Verification deferred · 2 queued findings.
- **Mixed checklist.** Six checked boxes include a build, a review and unspecified edits. Report the known IDs and unknown scope. Withhold the percentage until the coordinator maps source and wiring to the agreed scope.
- **Source complete.** Candidate c7 has 21/21 written (100%). One unresolved finding blocks routine verification. After that repair compare the real port flow against the recorded input and output. Independent review, fresh integration and release remain separate.

## Repeat the integrated trial

From a trusted controller checkout run `python3 -B -m unittest -v tests.test_type1`. Each disposable trial hands off a partial task, stalls at 30 active minutes, finishes independent work and assembles a candidate. Expect zero routine starts until the queued duplicate-save repair passes the original and preservation checks. The first port flow compiles declared Python source to temporary bytecode, runs that artifact and compares saved versions 1 and 2 with the reference. Expect five routine starts including the flow and full task. Removing the implementation blocks stale success and reopening it defers dispatch. This fixture cannot establish production speed or authorize release.

### Two changes in one file

Two verified fixes change separate functions in `drafts.py`. The coordinator applies both authorized changes and records the assembly as `c2`. The common reviewer uses [one verification request](CLI.md#verify-assembled-repairs) with `--finding left --finding right`. Both original checks and both preservation checks must pass on that same copy. A missing edit, executable mode mismatch or conflicting change prevents verification. A preservation failure keeps both findings open. Neither outcome permits a third repair.

If only the configuration changes later, reassemble with a new reference. Reuse independent proof for the unchanged toolbar. Request new checks for the affected draft behavior. A prior success note cannot resolve a failing original check.
