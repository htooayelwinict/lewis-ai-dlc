# Lewis AI-DLC v1.2 · Worked examples

These fictional examples show how to apply the [agent template](WORKFLOW.md). The expected outcomes are acceptance criteria.

## New product · Save and reopen a draft

| Brief | Example |
| --- | --- |
| Outcome | A writer can save a draft, close the app and resume editing later. |
| Proof | Save “Train leaves at 8”, restart the app and reopen the draft. The exact text appears once and can be edited. |
| Scope | One owner connects the editor to local storage. Cloud sync and deployment are outside scope. |
| Environment | Run the app in a fresh test profile. Record the revision and the startup and verification commands. |
| History | New flow. No failed repairs. |

Connect the editor, save operation and storage before polishing the toolbar. Restart the application to rule out an in-memory result. Once the flow works, automate the restart check. Run the required suite while a reviewer examines the same change.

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

## Quick checks for the person coordinating

- A repeated review finding after the first fix triggers immediate reassessment, even with one attempt left.
- A test runner that also times out on the unchanged baseline needs environment diagnosis. That result alone cannot justify a product rewrite.
- A new model, session, branch or issue title inherits the same unresolved behavior and repair history.
- A changed integration base needs fresh verification. Preserve the earlier evidence for comparison.
