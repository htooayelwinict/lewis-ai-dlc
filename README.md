# Lewis AI-DLC v1.8

Approve the design, then approve execution of one phased plan. For Type 1 new builds and ports, write and assemble all planned source before anyone runs routine checks or investigates the shared repair queue. Existing products retain baseline and reproduction checks. [See five scheduling decisions](EXAMPLES.md#five-scheduling-decisions).

Keep a [private change journal](WORKFLOW.md#change-tracking-and-learning) that ties each edit to a task, agent, reason and verification result. Use [autonomous recovery](WORKFLOW.md#autonomous-recovery) to investigate blockers, compare strategies and retain lessons for the next session.

**Two failed fixes end the patch cycle.** The controller checks the shared record before launching a repair. A third patch must be refused before it can run. A handoff never resets the count.

[Worker prompt and Brief](WORKFLOW.md) · [Run the controller](CLI.md) · [Engineering practices](PRACTICES.md) · [Worked examples](EXAMPLES.md)

## Install or upgrade

For v1.8 use a persistent checkout of this revision. Run `python3 -B -m dlc setup --global` there and restart Codex and Claude Code. This adds managed startup instructions for both agents. They run project setup on the first authorized development task and resume. [Project setup and checks](CLI.md#project-setup)

The previous v1.7 release can be staged for inspection with Bash.

```bash
set -eu
stage=$(mktemp -d)
git clone --depth 1 --branch v1.7 https://github.com/htooayelwinict/lewis-ai-dlc.git "$stage/controller"
cd "$stage/controller"
test "$(git rev-parse HEAD)" = "$(git rev-parse refs/tags/v1.7^{commit})"
mkdir "$stage/lewis-ai-dlc"
cp SKILL.md WORKFLOW.md CLI.md PRACTICES.md EXAMPLES.md "$stage/lewis-ai-dlc/"
printf 'Skill ready in %s/lewis-ai-dlc\n' "$stage"
```

Inspect the five files and place the entire `lewis-ai-dlc` folder in your agent’s skills directory (for example, `~/.codex/skills/`). For an upgrade, back up the old folder outside discovery, preserve local requirements and replace the folder as a unit. Reload skills and open the workflow through [SKILL.md](SKILL.md). Confirm v1.7, the Brief and both approvals. Restore the backup to roll back. Without skill discovery, give the agent the full workflow directly.

Use the trusted source checkout for the [controller](CLI.md) and offline trials. Enroll Type 1 projects only on a compatible controller. Never downgrade while tracking a project. Keep the authoritative runner, store, IDs, pinned baseline, budgets and repair history. Never initialize another ledger for ongoing work. Installation grants no hook trust, remote access or permission to act.

## Try it locally

From a trusted controller checkout with Git and Python 3.11+ on Linux or Python 3.13+ on macOS, try either offline path.

```bash
python3 -B -m tests.speed_demo
python3 -B -m tests.speed_demo --existing
```

Each trial saves and reopens a draft, builds an artifact and checks it. The repeat uses four fresh CLI processes. Look for an empty `repeat.executions` list and four reused results. The [repair walkthrough](CLI.md#try-the-complete-local-fixture) separately demonstrates a failed fix, a handoff and a verified patch. Neither trial needs a model account.

## Start with the outcome

1. Give the worker the [full prompt and completed Brief](WORKFLOW.md#brief). Choose a single user action and the fastest reliable check for its result.
2. Obtain design approval, then prepare the phased plan and obtain execution approval. Use [one shared plan](WORKFLOW.md#type-1-coding) or the [optional tracker](CLI.md#type-1-source-tracker). Pin verification after assembly and queued repairs for Type 1, before edits for existing products. Use `next PROJECT` to choose ready work, then `task PROJECT TASK` to run it or verify the evidence for reuse.
3. Record findings immediately and diagnose when eligible. When a queued repair is due, give it a stable behavior ID and fixed checks. Use the [controller](CLI.md) to run the repair. Keep its record across sessions and machines.

| If you're working on | Start here | Prove it with |
| --- | --- | --- |
| A new product or port | Connect one useful flow through the real components. | Write regression coverage alongside the flow. Run it after assembly and queued repairs. For a port, compare with the original. |
| An existing product | Capture the baseline and what must stay unchanged. Reproduce defects before fixing them. | Compare the before and after behavior on the same input and check for regressions. |

## The eight steps and Superpowers

| Step | What to do | Skill or check |
| --- | --- | --- |
| 1 | Understand the request and run the existing-product baseline. | Read the Brief, code and runtime. |
| 2 | Validate assumptions, alternatives and cause. | `superpowers:brainstorming` and `superpowers:systematic-debugging` |
| 3 | Obtain approval for the smallest lasting design. | Check state, replay, recovery and rollback where relevant. |
| 4 | Plan by dependency and obtain execution approval. | `superpowers:writing-plans` for larger plans |
| 5 | Build and test using the correct path. | `superpowers:test-driven-development` for corrections and existing behavior changes |
| 6 | Review the staged change before committing. | `superpowers:requesting-code-review`, independent reviewer, `code-review` and `superpowers:receiving-code-review` |
| 7 | Prove and integrate the result. | `superpowers:verification-before-completion` |
| 8 | Report what works, what remains and what shipped. | Evidence tied to the integrated revision |

Use [Superpowers](https://github.com/obra/superpowers) in your agent environment. The [worker instructions](WORKFLOW.md#how-to-use-the-skills) explain when to invoke each skill and how to document a missing tool. The controller runs independently with Python and Git.

## When a fix fails

| What happened | What happens next |
| --- | --- |
| The first fix failed | Write down which assumption failed. A second fix requires new evidence. |
| The second fix failed, two fixes undo each other, or a review finding recurs | Stop patching. Map shared blockers, challenge failed assumptions and have an independent reviewer check the selected alternative. |
| The evidence shows that the design is at fault | Use one independently reviewed replacement under advance feature approval. Obtain a separate owner decision for system-wide changes. Verify all affected checks together. |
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

For [independent work worth delegating](WORKFLOW.md#delegating-independent-work), the lead can [list local commands](CLI.md#tool-discovery) with `python3 -m dlc discover` on the project host when the phase allows it. Discovery never runs a helper. Native subagents and editor features can be available even when the list is empty.

After Type 1 assembly and repairs, or on existing work, offer routine checks only to [eligible idle Orca agents](WORKFLOW.md#optional-parallel-checks-through-orca) on stable inputs in the same worktree. Otherwise run them sequentially after coding and queued repairs. Finish focused checks before the full task. Reuse valid task results where allowed and verify integration fresh. See [how to compare results](PRACTICES.md#check-whether-the-workflow-is-faster).

Run `python3 -B -m tests.benchmark --samples 30` for paired measurements of a small edit with and without supervision. See [the benchmark method and results](CLI.md#local-verification-and-timing) for what those timings include.

## Sources and decisions

[See how the inputs fit together](PRACTICES.md#what-changed-and-why) and [trace each research practice to its source](PRACTICES.md#research-crosswalk). The two-fix limit is a design choice for this workflow. Measure its effect on your own delivery time and regressions.
