# Lewis AI-DLC v1.2 · Applying the workflow

Keep the core rules for every change. Use the practices below where they save time or address a real risk. Reuse existing project tooling and records.

## Before implementation

- **Size the plan to the risk.** For a clear local change, use a short brief. For a shared interface, migration or external write, agree on the contract, failure cases, ownership and rollback first. For stateful work, check what happens on interruption and replay.
- **Keep one short project guide.** Record the actual startup, reset, focused test and full verification commands. Automate checks for the right runtime, dependencies and services. Keep credentials out of logs.
- **Give each outcome a check.** Connect the requirement to one observable example, the task that implements it and its evidence. For a fix, capture current, expected and unchanged behavior. For a port, reuse the same input on both versions.

## While building

- **Isolate concurrent changes.** When parallel work could interfere, use separate worktrees, test data and runtime instances with their own logs. Size parallel work to build capacity. Give integration one owner and finish the current acceptance checks before opening unrelated feature work.
- **Shorten feedback.** Aim for useful automated feedback within ten minutes. If it takes longer, examine setup time, queues and slow checks. Keep the full required suite. Verify the actual UI, API or device path, including persisted results when relevant.
- **Protect the repair limit.** A changed diagnosis needs evidence. Set a time or cost limit for expensive investigations. Stop sooner if the next action cannot teach you anything. A handoff carries the failed attempts and the next unanswered question.

## At integration and release

- **Tie evidence to the exact change.** Record the revision, base, environment, input, expected and actual results, and any skipped checks. Review the fixes against earlier findings. Respect protected branches and required CI. Recheck after integration.
- **For products that use agents**, replay a small set of realistic cases, including tool failure, ambiguous responses and duplicate requests. Use safe test doubles for side effects. Confirm the final state and that no duplicate action occurred.
- **After an authorized release**, run a smoke check and inspect relevant errors, latency and the user outcome. Escalate regressions or use the agreed rollback within authority. Keep deployment status separate from local proof.

## Check whether the workflow is faster

Compare new builds and existing changes separately. Start with five comparable changes before and after adoption where available. Track time to the first working flow, time from brief to verified integration, build and review waits, rework, and regressions. Separate human effort from elapsed time. Include token cost when available. Compare medians and investigate slow cases. Treat a small sample as directional and keep the same quality checks.
