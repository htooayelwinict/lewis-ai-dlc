# Lewis AI-DLC v1.4

Lewis AI-DLC helps coding agents deliver verified changes quickly. Version 1.4 adds a [build and test plan](CLI.md#build-and-test-plans) to the local repair controller. It keeps the eight-step Superpowers workflow, [selected research](PRACTICES.md#research-crosswalk) and the two implementation paths from [v1.2](https://github.com/htooayelwinict/lewis-ai-dlc/tree/v1.2).

**Two failed fixes end the patch cycle.** The controller checks the shared record before launching a repair. A third patch must be refused before it can run. A handoff never resets the count.

[Worker prompt and Brief](WORKFLOW.md) · [Run the controller](CLI.md) · [Engineering practices](PRACTICES.md) · [Worked examples](EXAMPLES.md)

## Try it locally

From a trusted controller checkout with Git and Python 3.11+ on Linux or Python 3.13+ on macOS, try either offline path.

```bash
python3 -B -m tests.speed_demo
python3 -B -m tests.speed_demo --existing
```

Each trial saves and reopens a draft, builds an artifact and checks it. The repeat uses four fresh CLI processes. Look for an empty `repeat.executions` list and four reused results. The [repair walkthrough](CLI.md#try-the-complete-local-fixture) separately demonstrates a failed fix, a handoff and a verified patch. Neither trial needs a model account.

## Start with the outcome

1. Give the worker the [full prompt and completed Brief](WORKFLOW.md#brief). Choose a single user action and the fastest reliable check for its result.
2. Have the coordinator pin the [trusted plan](CLI.md#build-and-test-plans) with `python3 -m dlc plan`. Use `next PROJECT` to choose ready work, then `task PROJECT TASK` to run it or verify the evidence for reuse.
3. When a repair is needed, give it a stable behavior ID and fixed checks. Use the [controller](CLI.md) to run the repair. Keep its record across sessions and machines.

| If you're working on | Start here | Prove it with |
| --- | --- | --- |
| A new product or port | Connect one useful flow through the real components. | Run the flow, check the result, then add regression coverage. For a port, compare with the original. |
| An existing product | Capture the baseline and what must stay unchanged. Reproduce defects before fixing them. | Compare the before and after behavior on the same input and check for regressions. |

## The eight steps and Superpowers

| Step | What to do | Skill or check |
| --- | --- | --- |
| 1 | Understand the request and run the baseline. | Read the Brief, code and runtime. |
| 2 | Validate the plan, alternatives and cause. | `superpowers:brainstorming` and `superpowers:systematic-debugging` |
| 3 | Design the smallest lasting change. | Check state, replay, recovery and rollback where relevant. |
| 4 | Split by dependency and capacity. | `superpowers:writing-plans` for larger plans |
| 5 | Build and test using the correct path. | `superpowers:test-driven-development` for corrections and existing behavior changes |
| 6 | Review the staged change before committing. | `superpowers:requesting-code-review`, independent reviewer, `code-review` and `superpowers:receiving-code-review` |
| 7 | Prove and integrate the result. | `superpowers:verification-before-completion` |
| 8 | Report what works, what remains and what shipped. | Evidence tied to the integrated revision |

Use [Superpowers](https://github.com/obra/superpowers) in your agent environment. The [worker instructions](WORKFLOW.md#how-to-use-the-skills) explain when to invoke each skill and how to document a missing tool. The controller runs independently with Python and Git.

## When a fix fails

| What happened | What happens next |
| --- | --- |
| The first fix failed | Write down which assumption failed. A second fix requires new evidence. |
| The second fix failed, two fixes undo each other, or a review finding recurs | Stop patching. Alert the owner and get an independent diagnosis. |
| The evidence shows that the design is at fault | Replace the faulty design once within scope and run all affected checks together. |
| The replacement fails or there is no justified way forward | Escalate the affected issue with its evidence. Continue independent work. |

The limit applies to a proposed fix tested against the failure. Reproducing a bug, inspecting a trace or rerunning a diagnostic does not spend an attempt. A repeated review finding must be recorded under the same identifier.

## Where enforcement applies

The coordinator owns the repair history and verification commands. Run supervised repairs on one trusted machine. Use the same runner when handing work to someone on another machine. A separate database starts a separate history.

The controller governs the commands it launches. Copying the Markdown, opening a normal terminal or cloning this repository does not put an existing agent under supervision. A hook adds early feedback. The controller makes the decision before starting a repair. Use appropriate operating system isolation for untrusted code.

| Route | What the controller can check |
| --- | --- |
| A planned build or test | Whether the inputs and artifacts still match, which prerequisites passed, and whether another worker already claimed the task. These results never grant repair or review authority. |
| A reviewed local Git patch | Whether to start the application, whether the patch passes both kinds of checks and which content to export. Drafting outside the runner remains the coordinator's responsibility. |
| A trusted editor command | One bounded invocation and its resulting change. The command itself must honor the single-candidate contract. |
| [Supervised Codex](CLI.md#codex-setup) | The invocation, a single patch claim through the trusted hook, reported turn usage and the checked result. This requires a working sandbox and a dedicated, authorized profile. |

The reviewer reports recurring findings under a stable ID. An owner or reviewer can place an early `hold` on a serious problem. When another change lands first, the reviewer can `recheck` the accepted patch against the new base without reopening the repair budget. Confirm a fresh binding before using the gate.

## What counts as done

The integrated revision passes the real user flow and the required checks. The reviewer has checked the change and the team has resolved the findings. Report deployment separately. Release only with authorization and verify the result afterward.

## Speed on every change

Start with a working flow on new products or a measured baseline on existing work. Run focused tasks while developing. The controller blocks the full task until they pass, then reuses a matching successful result across handoffs. Start independent review alongside that full run. When a task is busy, take another ready task. See [how to compare results](PRACTICES.md#check-whether-the-workflow-is-faster).

Run `python3 -B -m tests.benchmark --samples 30` for paired measurements of a small edit with and without supervision. See [the benchmark method and results](CLI.md#local-verification-and-timing) for what those timings include.

## Sources and decisions

[See how the three inputs fit together](PRACTICES.md#what-changed-and-why) and [trace each research practice to its source](PRACTICES.md#research-crosswalk). The two-fix limit is a design choice for this workflow. Measure its effect on your own delivery time and regressions.
