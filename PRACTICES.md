# Lewis AI-DLC v1.7 · Applying the workflow

Keep the core rules for every change. Use the practices below where they save time or address a real risk. Reuse existing project tooling and records.

## What changed and why

| Input | Keep | How v1.7 uses it |
| --- | --- | --- |
| Lewis v0.1 | The eight steps, named skills, independent review, issue classes, four-phase diagnosis, blockers, hard stops and full Brief. | Invoke each skill at its decision point. Leave a short record of the result. One full review and one focused check of fixes keep review bounded. |
| Selected research | Small, observable changes, executable checks, preserved behavior, isolated parallel work and measured feedback. | Use the practices below when they reduce delay or address risk. |
| Lewis v1.2 | Two paths for implementation, a shared repair budget and speed measured through integration. | For Type 1, run the first real flow after assembly and queued repairs. Keep a failing regression before fixing a defect. Continue independent work. |
| Lewis v1.3 | A local controller for supervised repairs. | Reserve an attempt before launch, verify the resulting change against fixed checks and reject a third patch across handoffs. Require independent review and owner authority for one redesign. |
| Lewis v1.4 | Measured speed on both implementation paths. | Pin trusted tasks, reuse verified builds, admit independent work and start the full task only after focused work passes. |

Obtain design approval before planning and execution approval before starting. Update the same plan as evidence changes.

Three old defaults have changed. New builds and ports include test code but defer routine execution for everyone. Flaky reproduction needs a question and a time limit instead of a quota of 20 repeats. A loop triggers immediate reassessment, with replacement only for a proven structural cause. A generic skill cannot extend the two-fix ceiling.

## Reusing evidence across sessions

Read the [change journal](WORKFLOW.md#change-tracking-and-learning) before touching a previously repaired path. Compare the old symptom, input identity and preservation cases. A prior conclusion is useful only while those assumptions hold. Append contrary evidence under a new ID. During [recovery](WORKFLOW.md#autonomous-recovery), distinguish a new strategy from a renamed failed one by identifying which causal assumption changed and which test would disprove it.

## Research crosswalk

The links describe the source practices. The choices about when to apply them, the two-fix ceiling and the single replacement are Lewis's workflow decisions. These sources do not establish a speedup for a particular project.

| Source | What to use | What the next worker should find |
| --- | --- | --- |
| [Superpowers](https://github.com/obra/superpowers) | Name the skill at each decision point and keep an independent reviewer. | The eight steps in the worker prompt, the skill or equivalent used and the result. |
| [AWS AI-DLC profiles](https://github.com/awslabs/aidlc-workflows/blob/main/docs/guide/workflow-profiles.md) and [construction](https://github.com/awslabs/aidlc-workflows/blob/main/docs/reference/04-stages/construction.md) | Scale planning to risk. Limit retries and return to the stage that owns the cause. | A brief proportional to the change, a bounded recovery path and a named owner. |
| [GitHub Spec Kit](https://github.com/github/spec-kit) | Connect intent to the plan and executable tasks. Reuse existing decisions. | Each requested outcome maps to a task and check. |
| [Kiro Bugfix Specs](https://kiro.dev/docs/specs/bugfix-specs/) | Distinguish the defect, expected result and behavior to preserve. | The original check fails on the baseline and the preservation checks pass. Both pass on a successful fix. |
| [OpenAI repair loops](https://developers.openai.com/cookbook/examples/codex/build_iterative_repair_loops_with_codex) | Separate changes from validation. Stop on success, exhausted budget, stalled evidence or a human decision. | Each attempt records what changed and which failures remain. A new hypothesis explains what another attempt can teach. |
| [OpenAI harness engineering](https://openai.com/index/harness-engineering/) | Make verification available to agents. Encode repeatable rules in tools. | A short project guide, isolated runtime, observable user flow and machine checks for recurring mistakes. |
| [Anthropic long-running agents](https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents) | Complete a small working increment and leave reproducible state for the next session. | Startup instructions, current revision, a smoke check, latest proof and one next action. |
| [Claude Code best practices](https://code.claude.com/docs/en/best-practices) | Provide a clear success signal. Use deterministic checks where instructions alone are unreliable. | The actual check result, human findings and a local control before a supervised edit. |
| [DORA small batches](https://dora.dev/capabilities/working-in-small-batches/) and [test automation](https://dora.dev/capabilities/test-automation/) | Work in small increments and shorten automated feedback. | Time to useful feedback, queue delays, rework and regressions alongside delivery time. |
| [GitHub protected branches](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches) | Tie required checks to the relevant revision and trusted reporting source. | The checked base and head, the actual CI result and which branch rules are active. |

## Choose the shortest path that still proves the change

| Work | First useful evidence | Add only where needed |
| --- | --- | --- |
| Local correction | Failing example and a nearby preserved case. | A short cause and fix decision in the task record. |
| New product or port | One real user action, plus the original example for a port. | Detailed task planning when dependencies warrant it. |
| Shared contract, state or external write | Agreement on inputs, outputs, ownership and failure modes. | A transition table, crash recovery, replay checks and rollback before implementation. |
| Repeated failure across features | One register of related symptoms with evidence. | An independent diagnosis and a scoped design decision before replacing code. |

For each step, reuse matching evidence or record the smallest new observation that changes the decision. Keep final verification fresh. A brief can be short even when every field has an answer.

## Before implementation

- **Size the plan to the risk.** For a clear local change, use a short brief. For a shared interface, migration or external write, agree on the contract, failure cases, ownership and rollback first. For stateful work, check what happens on interruption and replay.
- **Keep one short project guide.** Record the actual startup, reset, focused test and full verification commands. Automate checks for the right runtime, dependencies and services. Keep credentials out of logs.
- **Give each outcome a check.** Connect the requirement to one observable example, the task that implements it and its evidence. For a fix, capture current, expected and unchanged behavior. For a port, reuse the same input on both versions.

## While building

Follow [Type 1 coding](WORKFLOW.md#type-1-coding) for new builds and ports. Use the shared source plan and preserve active time across handoffs. Apply the verification practices below only after assembly and repair prerequisites. Existing products keep their baseline and early checks.

- **Define the candidate.** In the [task plan](CLI.md#build-and-test-plans), include the scripts, configuration, lockfiles and sources each command consumes. Name every required generated file. Pin the toolchain identity and keep tools stable on the runner. Leave out unrelated inputs only if the command can run correctly without them.
- **Reuse evidence deliberately.** Read `next` before scheduling work. Prefer a ready independent task over waiting on a live claim. Check whether the result was executed or reused and inspect the recorded output. A past baseline is historical evidence. Only a current passing flow or the original existing baseline can unlock the focused work.
- **Make repetitions explainable.** For a failed check, timeout or known stale run with restored inputs, record what changed in the evidence and what one more observation can teach. Use the single bounded diagnostic if justified. Unknown outcomes require investigation. Never use a fresh task to repeat a repair or skip a review.

- **Protect concurrent checks.** Follow the [Orca eligibility rules](WORKFLOW.md#optional-parallel-checks-through-orca). Keep one source editor and stable inputs. Isolate outputs, data, ports and logs. When isolation is uncertain, defer routine checks. Record findings immediately, reconcile their impact and diagnose when eligible.
- **Shorten feedback.** Aim for useful automated feedback within ten minutes. If it takes longer, examine setup time, queues and slow checks. Keep the full required suite. Verify the actual UI, API or device path, including persisted results when relevant.
- **Protect the repair limit.** A changed diagnosis needs evidence. Set a time or cost limit for expensive investigations. Stop sooner if the next action cannot teach you anything. A handoff carries the failed attempts and the next unanswered question.
- **Keep shared state on one runner.** The coordinator chooses the stable behavior ID and pins the target and preservation checks. Use the same runner from each device through an existing authorized connection. Never synchronize a live database by copying it between devices. If access is lost, defer the affected repair and continue independent work.
- **Keep the checks meaningful.** Give the reviewer the original symptom, the failing example and the attempted changes. Record a recurring finding under the same ID. A new title does not make it a new problem. Investigate a broken test runner separately from a failed product check.

## At integration and release

- **Tie evidence to the exact change.** Record the revision, base, environment, input, expected and actual results, and any skipped checks. Review the fixes against earlier findings. Respect protected branches and required CI. Recheck after integration.
- **For products that use agents**, replay a small set of realistic cases, including tool failure, ambiguous responses and duplicate requests. Use safe test doubles for side effects. Confirm the final state and that no duplicate action occurred.
- **After an authorized release**, run a smoke check and inspect relevant errors, latency and the user outcome. Escalate regressions or use the agreed rollback within authority. Keep deployment status separate from local proof.

## Check whether the workflow is faster

Compare cold and repeat work on the same inputs and runner. The [offline trial](CLI.md#build-and-test-plans) counts actual launches separately from elapsed time. Include validation and controller startup in the repeat. For a slow step, record setup, queue time, execution and review separately. Compare controller overhead with the same operation on the same hardware without it. Report median and p95 where sample size permits. An isolated benchmark measures overhead only.

Compare new builds and existing changes separately. Start with five comparable changes before and after adoption where available. Track time to written source, stalled time, verification rework, time to the first working flow, time from brief to verified integration, build and review waits, rework, and regressions. Separate human effort from elapsed time. Include token cost when available. Compare medians and investigate slow cases. Treat a small sample as directional and keep the same quality checks.
