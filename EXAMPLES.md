# Lewis AI-DLC v1.5 · Worked examples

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

Connect the editor, save operation and storage before polishing the toolbar. Restart the application to rule out an in-memory result. Once the flow works, automate the restart check. Finish all planned coding and resolve the queue before outstanding focused checks and the full suite. Obtain both reviews on the same staged change.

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

### From skill to evidence

1. Use `superpowers:brainstorming` to compare a time delay, a button lock and a stable edit identity. Use `superpowers:systematic-debugging` to trace the retry through storage. Both clicks reach the same write, but a separate edit also looks like a retry.
2. Keep the tasks in the Brief for a small local change. Invoke `superpowers:writing-plans` if the change spans clients, storage and a migration with separate owners. Define the version contract first.
3. Use `superpowers:test-driven-development` to capture the duplicate and preserve two legitimate edits. The [CLI walkthrough](CLI.md) exercises a small, deterministic version of these checks.
4. Use `superpowers:requesting-code-review` and `code-review` on the candidate. With `superpowers:receiving-code-review`, check a reviewer's claim that a different draft with the same version could be dropped. The preservation check must retain both drafts.
5. Use `superpowers:verification-before-completion` to confirm the integrated result. For a real app, replay a lost acknowledgement and reopen both drafts. The small controller fixture alone cannot prove persistence in that app.

## Handoff during an existing change

Try `python3 -B -m tests.speed_demo --existing`. The runner pins and measures the original source before the fixture changes its storage filename. The next worker keeps the original baseline, along with any still-valid build and check results. Renaming a baseline input after that measurement does not prevent the coordinator from revising a later focused task.

For a larger plan, imagine two focused checks named `storage` and `display`. With eligible idle Orca agents and isolated outputs, these can overlap on stable inputs. Otherwise run them sequentially after coding and repairs. If the storage input changes during execution, inspect the stale run. A genuinely new input has its own identity. Restoring the exact earlier bytes permits one documented diagnostic on that identity. If the supervisor was lost, investigate the unknown outcome first. The full task stays blocked until both focused checks pass.

## Quick checks for the person coordinating

- A repeated review finding after the first fix triggers immediate reassessment, even with one attempt left.
- A test runner that also times out on the unchanged baseline needs environment diagnosis. That result alone cannot justify a product rewrite.
- A new model, session, branch or issue title inherits the same unresolved behavior and repair history.
- A changed integration base needs fresh verification. Preserve the earlier evidence for comparison.

## Five scheduling decisions

| Situation | Coordinator decision |
| --- | --- |
| Storage fails during phase one and the final review later finds a display defect. | Trace the storage failure now. Keep independent display and test coding moving through the last phase. Resolve storage in the single queue, then reopen that queue for the review finding. Reconcile dependencies and rerun affected checks before delivery. |
| The only terminal has finished a job but its live assignment is unclear. | Leave it untouched. Keep coding and run routine checks sequentially after the queue. |
| Two reports describe the same dropped draft and a build used a changed schema. | Link both reports to the same behavior and history. Invalidate the build and dependent evidence, retain unrelated proof and check live claims before rescheduling on stable inputs. |
| A broken schema blocks the editor but toolbar work remains. | Finish the toolbar first. Only if every remaining coding task is blocked, document why and advance just the authorized schema prerequisite. Verify the failure and preserved cases, reconcile the plan and resume coding. |
| A successor inherits a failed fix and an interrupted task. | Recover the original record and investigate the unknown result without replaying it. Require fresh evidence and a different hypothesis for a second fix. Stop after its failure or any earlier loop trigger. |
