<h1 align="center">
  <img src=".github/assets/lewis-ai-dlc.svg" width="100%" alt="Lewis AI-DLC · Coordinate agents. Verify every change.">
</h1>

<p align="center">
  <strong>A workflow for coding agents and a local Python controller for builds, tests and repairs.</strong><br>
  Keep the plan, the evidence and the history of failed fixes across agent handoffs.
</p>

<p align="center">
  <a href="#start-in-your-coding-agent"><strong>Start in chat</strong></a> &nbsp;·&nbsp;
  <a href="#quickstart">Terminal</a> &nbsp;·&nbsp;
  <a href="#install-or-upgrade">Install</a> &nbsp;·&nbsp;
  <a href="#delegate-one-task">Orchestration</a> &nbsp;·&nbsp;
  <a href="WORKFLOW.md">Workflow</a> &nbsp;·&nbsp;
  <a href="CLI.md">CLI reference</a> &nbsp;·&nbsp;
  <a href="EXAMPLES.md">Examples</a>
</p>

---

**Your agent fixed the form. Did the export still drop the leading zero?**

One agent fixes a postal code that changes from `02139` to `2139`. A second agent traces the CSV path without editing anything. The lead checks the saved record, reopens the form and reads the raw export. All three must show `02139`.

With **Lewis AI-DLC v1.8**, you approve the design and then one phased plan. When a new agent picks up the task, it inherits the original failure, the behavior to preserve and the number of fixes already tried.

## Start in your coding agent

Already have **Codex, Claude Code, Antigravity or another coding agent** open? You can do the setup in that chat. Your agent needs permission to read files and run local commands. If it can only answer questions, use the [terminal quickstart](#quickstart).

### 1. Open the project you want to work on

Open your app’s folder in the coding tool. For a new project, open an empty folder. If you use a remote workspace, keep the project and the controller on that same machine.

### 2. Paste this into the chat

```text
Set up Lewis AI-DLC for this chat. First show me the project root,
current branch if any, and any existing AI-DLC setup. Keep my project
files and global settings unchanged during this step.

Check for Git and Python 3.11+ on Linux or 3.13+ on macOS.
From my trusted controller folder, check "python3 -B -m dlc discover --help".
Reuse that copy if it supports the command.
If I need a copy, clone the following preview into a separate folder
outside my project. Never overwrite an existing checkout.
https://github.com/htooayelwinict/lewis-ai-dlc.git
Branch: htooakalewis/dlc-tool-discovery-plan

Read SKILL.md and WORKFLOW.md there and follow them in this chat.
Tell me the controller path, the two approvals you will wait for,
and what setup would change in my project. Wait for my first task.
```

**Check the reply.** The agent should name two different folders, identify **design approval** and **execution approval**, and explain the project changes. If it cannot read the controller, grant access to that folder or share the [workflow](WORKFLOW.md) directly.

### 3. Give it a real task

Replace the example below with one thing a user should be able to do and one thing that must keep working.

```text
A customer saves postal code 02139. After reopening the form it shows 2139.
Keep all five digits in the form and CSV export. Existing codes must still work.
Use synthetic data only. Keep the work local and ask before delegating.

Complete the Brief with me. Show me the design first and wait.
```

For a bug in an existing app, expect the agent to reproduce it before editing. For a new build or port, expect the agent to write source and tests together and defer routine runs and helper searches until assembly and queued repairs are complete.

### 4. Approve each step when you’re ready

Send these replies separately, after reviewing what the agent shows you.

**After the design**

```text
I approve the design. Show me one phased plan and how you’ll verify it.
Wait for my approval before starting.
```

**After the plan**

```text
I approve this plan for local execution. Follow the project rules.
From the controller folder, follow CLI.md for project setup before
source edits. Preserve my existing instructions and tracking history.
Read the updated instructions now and show me the setup --check result.
If anything is missing, stop and explain it before continuing.
```

### 5. Check that setup worked

Look for **`"ready": true`** and **`"missing": []`** in the result of `setup --check`. On a standard project the agent adds or updates one managed section in each of `AGENTS.md` and `CLAUDE.md`. A successful check confirms file coverage only.

If the check lists gaps, have the agent explain them before proceeding. Keep the original runner and records for an existing supervised project. If project rules prohibit instruction edits, follow the [private tracking alternative](WORKFLOW.md#project-setup).

**Next session** · Give the agent the saved controller path and ask it to resume from the existing plan and journal. For automatic startup instructions in Codex or Claude Code, see [Install or upgrade](#install-or-upgrade).

## Quickstart

**Git** &nbsp;·&nbsp; **Python 3.11+** on Linux or **3.13+** on macOS &nbsp;·&nbsp; **Standard library only**

Get the [tool discovery preview](https://github.com/htooayelwinict/lewis-ai-dlc/pull/1). If you already have this branch, open its root directory and skip the clone.

```bash
git clone --single-branch --branch htooakalewis/dlc-tool-discovery-plan \
  https://github.com/htooayelwinict/lewis-ai-dlc.git
cd lewis-ai-dlc
```

From the trusted controller directory, try discovery on the machine where your project runs. This standalone preview needs no project setup, account or model call. During a new build or port, [defer discovery until after assembly and repairs](#delegate-one-task).

```bash
python3 -B -m dlc discover
```

On a Linux host with Orca IDE, Codex and Antigravity, you might see the following.

```json
[
  {"command": "orca-ide", "name": "Orca IDE"},
  {"command": "codex", "name": "Codex"},
  {"command": "agy", "name": "Antigravity"}
]
```

**`[]` is a successful result.** Discovery lists executable files on your path. It never launches a helper, contacts a provider or checks your login. Your editor may still offer native agents.

<details>
<summary><strong>Which commands does discovery recognize?</strong></summary>

The built-in search order is Orca IDE, Claude Code, Codex, Kiro, Grok Build, Antigravity and Devin CLI. Linux accepts only `orca-ide` for Orca IDE because `orca` can be a screen reader. macOS tries `orca-ide` first, then `orca`.

Pass extra command names individually. Discovery searches absolute directories in `PATH`, skips paths supplied as names and reports aliases of the same executable once.

```bash
python3 -B -m dlc discover --tool local-helper --tool another-helper
```

See [lookup rules and exit codes](CLI.md#tool-discovery).

</details>

### Try it locally

Run a complete offline example for a new build or an existing product. Each example uses a temporary project, saves and reopens a draft, builds an artifact and checks the result.

```bash
python3 -B -m tests.speed_demo
python3 -B -m tests.speed_demo --existing
```

Look for **four reused results** and **`repeat.executions` equal to `[]`**. Four fresh CLI processes checked the prior evidence without running those tasks again. To see a failed fix survive a handoff, follow the [repair walkthrough](CLI.md#try-the-complete-local-fixture).

## Choose your workflow

Use the [full Brief](WORKFLOW.md#brief) to record scope, authority, proof, environment and prior attempts. Pick the starting point that fits the work.

| Starting point | First move | When to check |
| --- | --- | --- |
| **Type 1 · New build or port** | Write the source, wiring and tests for every planned deliverable. Record findings as you go. | Assemble the candidate, then work through the shared repair queue. After it clears, run the real flow first. Compare a port with its reference. |
| **Existing product** | Pin the baseline before editing. Reproduce the failure and capture a working case. | Test the correction on the same inputs, including the behavior to preserve. Run focused checks before the full suite. |

[Five scheduling examples](EXAMPLES.md#five-scheduling-decisions) · [Type 1 source tracker](CLI.md#type-1-source-tracker) · [Build and test plans](CLI.md#build-and-test-plans)

## Delegate one task

For a Type 1 project, **wait until assembly and queued repairs are complete** before discovery or helper searches. On an approved task, first decide whether independent help is worth the handoff. If checking it yourself is faster, do that.

Once delegation and data sharing are allowed, run `python3 -m dlc discover` on the project host. Check the actual executable, workspace, account, cost and permissions. The lead chooses the first suitable route.

| In order | How the lead hands off the work |
| --- | --- |
| **01 · Orca IDE** | Confirm the session CLI and target workspace. Prefer the confirmed `ORCA_CLI_COMMAND` even if discovery misses it. Follow the [installed orchestration guide](CLI.md#orca-and-handoffs). If the selected CLI fails, stop and report the error without switching builds. |
| **02 · Native agent** | If Orca is unavailable, assign the task directly to a permitted subagent in the current environment. |
| **03 · One-shot CLI** | If native help is unavailable, use a documented command only with explicit permission to invoke it **and** share the relevant data. |
| **04 · Solo** | Keep going locally if no helper qualifies. No installation is required. |

**Example handoff** &nbsp;·&nbsp; One owner keeps the edit. One helper traces the data.

> At the agreed revision, trace the approved CSV import and export paths for synthetic postal code `02139`. Read only. Report the first conversion with file and line references, or show where all five digits survive. Return evidence to this task. No edits or further delegation.

If delivery is uncertain, check the original channel before reassigning the task. The lead verifies the returned evidence and still arranges independent review. For concurrent tests, follow the stricter [idle Orca worker rules](WORKFLOW.md#optional-parallel-checks-through-orca). Otherwise run checks sequentially.

## From brief to verified change

| Step | What the team records |
| --- | --- |
| **1 · Understand** | The user action, scope, starting revision and existing baseline where applicable. |
| **2 · Validate** | Assumptions, alternatives and the cause of any failure. |
| **3 · Design** | The smallest lasting change, its risks, rollback and **design approval**. |
| **4 · Plan** | One phased plan with dependencies, owners, checks and **execution approval**. |
| **5 · Build** | Source progress, findings and test evidence in the order appropriate to the project. |
| **6 · Review** | Independent review of the staged change and the outcome of each finding before commit. |
| **7 · Verify** | The integrated revision, the real user flow and fresh results for required checks. |
| **8 · Report** | What worked, what remains and whether a separately authorized release or deployment happened. |

Follow the [worker instructions](WORKFLOW.md) for each step. The [skills guide](WORKFLOW.md#how-to-use-the-skills) covers [Superpowers](https://github.com/obra/superpowers), test-driven corrections, review and what to do when a skill is unavailable.

**Ready to hand off?** Check the full task, `complete` and any blockers. An empty list of ready tasks can mean work is blocked. When fixes share a file or inputs change, have the authorized reviewer [verify the assembled repairs](CLI.md#verify-assembled-repairs) before dependent work resumes.

### When a fix fails

**Two failed fixes end the patch cycle, even across handoffs.** Keep the same behavior ID and [private change journal](WORKFLOW.md#change-tracking-and-learning). Record the failed assumption and new evidence before a second attempt. Reproduction and diagnostics alone do not spend an attempt.

Stop earlier if fixes undo each other or a review finding recurs. Preserve the history and have an independent reviewer assess alternatives. A single feature replacement needs applicable advance approval or a separate owner decision. System-wide changes always need an owner decision. If the replacement fails, escalate the issue and continue unrelated work. [Recovery rules](WORKFLOW.md#autonomous-recovery)

<details>
<summary><strong>Where the controller can enforce the rules</strong></summary>

Keep the authoritative runner, `DLC_STATE`, project and behavior IDs, approved baseline and budgets across sessions. A new store starts a separate history. The controller governs commands it launches. The coordinator remains responsible for manual actions, other terminals and evidence from helpers.

- **Planned checks** use `next PROJECT` and `task PROJECT TASK` to inspect prerequisites, claims, inputs and artifacts. Reuse valid results where permitted. Verify the integrated revision fresh.
- **Supervised repairs** check the shared budget before launch and test the original failure and preservation cases. A trusted editor must produce a single candidate. [Supervised Codex](CLI.md#codex-setup) also requires a dedicated authorized profile, a trusted hook and a working sandbox.
- **Review** stays independent. A reviewer can put a serious finding on `hold` or `recheck` an accepted patch against a changed base. Confirm the current binding before using the gate.

For timings, run `python3 -B -m tests.benchmark --samples 30`. Read [what the benchmark measures](CLI.md#local-verification-and-timing) before comparing results.

</details>

## Install or upgrade

For regular use, keep this trusted checkout in a stable location. Choose the setup that matches where you want instructions loaded. Back up existing instructions before changing them.

<details>
<summary><strong>Codex and Claude Code · User-wide startup</strong></summary>

Run from the controller checkout. These commands maintain and check managed blocks in `~/.codex/AGENTS.md` and `~/.claude/CLAUDE.md`.

```bash
python3 -B -m dlc setup --global
python3 -B -m dlc setup --global --check
```

Restart Codex and Claude Code. Reapply after an upgrade or a change to the controller or Python path. To disable startup, remove only the managed blocks or restore your backup.

</details>

<details>
<summary><strong>One Git project · Repository instructions</strong></summary>

For a portable project, set `PROJECT_ROOT` to its absolute path. Run from the controller checkout with permission to update the project's `AGENTS.md` and `CLAUDE.md`.

```bash
python3 -B -m dlc setup --repo "${PROJECT_ROOT:?Set PROJECT_ROOT first}"
python3 -B -m dlc setup --repo "$PROJECT_ROOT" --check
```

Keep the returned private record paths. For a supervised project, use the existing store and add `--project org/name` with its actual ID to both commands. Log the setup edits in the journal and repeat the check. [Project setup and recovery](CLI.md#project-setup)

</details>

<details>
<summary><strong>Previous release · Inspect the v1.7 portable skill</strong></summary>

This Bash snippet stages the five v1.7 guidance files for inspection. Use the preview checkout above for discovery.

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

Inspect the folder, back up your old copy outside skill discovery and preserve local requirements. Copy the entire `lewis-ai-dlc` folder into your agent's skills directory, such as `~/.codex/skills/`. Reload skills and confirm the version and both approvals in `SKILL.md`. Restore the backup to roll back. Never downgrade an active controller or initialize a new ledger for ongoing work.

</details>

---

<p align="center">
  <a href="SKILL.md">Skill entry point</a> &nbsp;·&nbsp;
  <a href="PRACTICES.md">Engineering practices</a> &nbsp;·&nbsp;
  <a href="PRACTICES.md#research-crosswalk">Research sources</a><br>
  <sub>Illustration inspired by <a href="https://isoglow.dev/">ISO-GLOW</a></sub>
</p>
