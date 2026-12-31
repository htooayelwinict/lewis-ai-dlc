# Lewis AI-DLC v1.8 controller

The [workflow](WORKFLOW.md) governs direct shell actions and every agent. Keep the authoritative store. The optional Type 1 tracker guards this controller’s routine launches. Unenrolled and existing-product plans keep their previous behavior.

Run `python3 -m dlc` from a **trusted copy of this controller**. The runner owns the repair record, launches one editor, checks the actual changes and exports a verified Git patch. Only explicit project setup writes managed instruction files in the active worktree. Repair commands operate in scratch.

Use Git and Python 3.11+ on Linux, or Python 3.13+ on macOS with POSIX `waitid`, `WNOWAIT`, process groups and `flock`. There are no Python package dependencies. Check `python3 --version` in the same shell that will run the tests. On macOS, an older system Python may lack the required APIs. Put the compatible interpreter first on the test shell's `PATH` so the fixtures use it too. Keep the temporary directory and controller state outside Git worktrees.

Version 1.7 adds a [private journal](#change-journal) and [delegated feature recovery](#feature-recovery) alongside [Type 1 source tracking](#type-1-source-tracker) and [build and test plans](#build-and-test-plans). Keep the same trusted store and behavior IDs when updating. The first plan adds a separate table on that runner. It leaves existing case records, budgets, hook claims and approvals alone. Regenerate and review any dedicated hook that refers to an older controller path. The offline suite exercises a simulated Codex turn. Live editing requires separate validation.

## Tool discovery

Run from a trusted controller checkout on the project host. No project setup, Git repository or runner store is required. Discovery ignores `DLC_STATE` and `--state`. Add `-B` to suppress Python bytecode caches in the controller checkout.

```sh
python3 -m dlc discover
python3 -B -m dlc discover --tool local-helper --tool another-helper
```

The command prints one JSON list and exits 0, including when the result is `[]`. Here is an example with three matches.

```json
[
  {"command": "claude", "name": "Claude Code"},
  {"command": "codex", "name": "Codex"},
  {"command": "agy", "name": "Antigravity"}
]
```

Discovery checks these names in order.

| Tool | Command |
| --- | --- |
| Orca IDE | `orca-ide`, then `orca` only on macOS |
| Claude Code | `claude` |
| Codex | `codex` |
| Kiro | `kiro-cli` |
| Grok Build | `grok` |
| Antigravity | `agy` |
| Devin CLI | `devin` |

Repeat `--tool NAME` or `--tool=NAME` to append literal command names in the supplied order. Each extra uses its command as its display name. Values must fully match `[A-Za-z0-9_][A-Za-z0-9_.+-]*`. Discovery skips other values, paths and missing commands. A missing argument or unknown option is a usage error (exit 2). Both Orca names are reserved. On Linux, discovery ignores bare `orca` even when explicitly supplied.

Only absolute directories in `PATH` count. An unset, empty or entirely relative path yields `[]`. The first matching executable regular file wins. Repeated names and links to the same file produce one row. Shell functions and shell aliases are outside this lookup. Confirm the actual executable before use, especially if your shell searches relative directories.

Discovery never runs candidates, checks accounts or sessions, contacts providers or writes an inventory. A match proves only that a command resolves to an executable. Check identity, availability, sign-in requirements, cost and permission separately before use. Editor features and native helpers may exist without a command.

## Try the complete local fixture

From the controller root, run this block in Bash. It creates a private temporary store and a separate one-file repository. The editor is an ordinary local Python subprocess. The first change loses legitimate edits, the second deduplicates by identity. Only the last two Git commands touch the example checkout after setup.

```bash
set -eu
lab=$(cd "$(mktemp -d)" && pwd -P)
export DLC_STATE="$lab/state"
python3 -m tests.fixture "$lab/repo"
python3 -m dlc init

demo_version() {
  python3 -c 'import json,sys; print(json.load(sys.stdin)["version"])' < "$lab/result"
}

python3 -m dlc register demo/notes save-once --repo "$lab/repo" \
  --owner lead --reviewer peer --original tests/fixtures/original.py \
  --preserve edits=tests/fixtures/preserve.py > "$lab/result"

python3 -m dlc run demo/notes save-once --expect "$(demo_version)" \
  --by editor --why "suppress subsequent clicks" \
  -- python3 "$PWD/tests/fixtures/change.py" swap > "$lab/failed" || test "$?" = 1
mv "$lab/failed" "$lab/result"
python3 -m dlc status demo/notes save-once

python3 -m dlc diagnose demo/notes save-once --expect "$(demo_version)" \
  --by next-editor --why "reproduce on the pinned base" > "$lab/diagnosed" || test "$?" = 3
mv "$lab/diagnosed" "$lab/result"
printf '%s\n' 'The second edit has version 2, but the first patch rejects every nonempty list.' > "$lab/trace"
python3 -m dlc evidence demo/notes save-once --expect "$(demo_version)" \
  --by next-editor --trace "$lab/trace" --challenge "a nonempty list does not identify a retry" > "$lab/ready"
mv "$lab/ready" "$lab/result"

python3 -m dlc run demo/notes save-once --expect "$(demo_version)" \
  --by next-editor --why "match draft and version" \
  -- python3 "$PWD/tests/fixtures/change.py" good > "$lab/verified"
mv "$lab/verified" "$lab/result"
python3 -m dlc export demo/notes save-once --expect "$(demo_version)" > "$lab/change.patch"
git -C "$lab/repo" apply --check "$lab/change.patch"
git -C "$lab/repo" apply --index "$lab/change.patch"
python3 -m dlc history demo/notes save-once
printf 'Inspect the example in %s\n' "$lab"
```

Expect one failed repair, one reproduction, evidence and a verified change with both checks passing. The `bad` fixture instead reproduces the original bug. Use it in place of `good` in a separate example to observe the alternating regression and stop. The export must then fail. The fixture also accepts `noop`.

## Set up the authoritative runner

1. Pick one trusted runner, a private directory **outside all checkouts** on its local filesystem, a trusted controller version and a local Git repository with the required objects. The path must be absolute and resolved. Set `DLC_STATE` or put `--state PATH` before the subcommand. Run `init` once on a new directory. Existing directories are refused. Keep the store, its evidence and the runner's Git objects together.
2. The coordinator maps each unresolved behavior to a stable lowercase `PROJECT BEHAVIOR` pair, for example `demo/notes save-once`. IDs start with a letter or digit and allow letters, digits, dot, underscore and hyphen. The optional slash separates organization and project. Use the same pair through renames, branches and handoffs. Use the GitHub repository's full name for GitHub events.
3. Register once on the intended base. Registration pins the repository's current HEAD commit, the original and preserved check sources, budgets and distinct owner and reviewer IDs. A repeat cannot replace the record. Registration requires a failing original and passing preservation checks on a clean snapshot. The editor never sees staged or unstaged local changes.

```bash
export DLC_STATE="$HOME/.local/state/dlc-runner"
python3 -m dlc init
python3 -m dlc register demo/notes save-once --repo "$HOME/src/notes" \
  --owner lead --reviewer peer --original "$HOME/checks/duplicate.py" \
  --preserve edits="$HOME/checks/edits.py" --seconds 180 --wall 720
```

Supply one or more unique `--preserve NAME=FILE` arguments. Reserve `original` and `coding` for the controller. Each file is a standalone UTF-8 Python program up to 64 KiB. The runner executes the stored source via `python3 -I -B -c` in the candidate directory, with an isolated home. Use relative paths, explicit imports or subprocesses. Read the behavior independently. Keep tests and expectations outside editable code. A check must leave the tree unchanged. Exit **0** for pass, **10** for an observed product mismatch, anything else for a broken check. See [original](https://github.com/htooayelwinict/lewis-ai-dlc/blob/v1.7/tests/fixtures/original.py) and [preserved](https://github.com/htooayelwinict/lewis-ai-dlc/blob/v1.7/tests/fixtures/preserve.py).

### Orca and handoffs

For [independent work](WORKFLOW.md#delegating-independent-work), the lead selects the [Orca IDE CLI](https://orca.dev/docs/cli/overview) **after discovery**. Discovery only checks PATH. It cannot choose the session's CLI or the target workspace.

Replace `ORCA` throughout with the executable selected by the installed Orca skill. Use the confirmed session command (`ORCA_CLI_COMMAND`) even if discovery lists a different build or no match. Without a supplied command, follow the skill's environment rules. On Linux outside a managed session or development checkout, use confirmed `orca-ide`. Skip ambiguous bare `orca` on Linux because it may be the GNOME screen reader.

If the selected executable fails, stop the handoff and report the exact error. Never silently switch builds.

1. Confirm the project host and target workspace. Run `ORCA agent installed --worktree active --json` to [list enabled tools](https://orca.dev/docs/cli/reference) only if the target is active. Otherwise replace `active` with the verified workspace selector.
2. Run `ORCA skills get orchestration --full` and follow the [installed orchestration guide](https://orca.dev/docs/cli/orchestration) to assign the work once on that same host and workspace. Resolve uncertain delivery in the original channel before any reassignment.

For supervised repairs in Orca, select the existing project on the authoritative host, open its terminal, change to the trusted controller root and set the same `DLC_STATE`. Use a persistent terminal or tmux for long runs. A second machine can use another Orca terminal on that host or an existing authorized connection.

```bash
ssh runner 'cd "$HOME/tools/lewis-ai-dlc" && DLC_STATE="$HOME/.local/state/dlc-runner" python3 -m dlc status demo/notes save-once'
```

Use the runner's actual paths. Never copy, synchronize or mount a live database between machines. When disconnected, defer that behavior. The runner uses short SQLite transactions and a per-attempt lease. A durable reservation precedes the process. Work on other behaviors can continue.

## Project setup

From a trusted, persistent v1.8 controller checkout run the first command once per upgrade. It installs the startup instructions in `~/.codex/AGENTS.md` and `~/.claude/CLAUDE.md` with this interpreter and controller location. Reapply after moving either. Agents follow these instructions when their clients load them. There is no background file watcher.

```sh
python3 -B -m dlc setup --global
python3 -B -m dlc setup --global --check
python3 -B -m dlc setup --repo "$PROJECT_ROOT"
python3 -B -m dlc setup --repo "$PROJECT_ROOT" --check
```

The project commands maintain one marked block in each root instruction file and report the record paths. Use an absolute project root. An existing `docs/plan.md` and Git-ignored `docs/progress.md`, `docs/changes.md`, `docs/blockers.md` and `docs/learnings.md` are reused. Check that these files are outside declared inputs. Pass `--record changes=docs/sdk-changes.md` or other existing custom paths at first setup. Keep private records out of tracked files and build inputs. New files default to a private workspace directory under `~/.local/state/lewis-ai-dlc/` keyed by the resolved root. Keep the returned mapping across sessions. When moving a workspace, recover the original records first.

On first setup with an authoritative runner, use its existing `DLC_STATE` and add `--project org/name` to reuse or start the controller journal. Confirm any prior enrollment before starting. Use journal entries for changes and lessons and the original plan for work status. Run `progress PROJECT` for Type 1 source progress or, without enrollment, the pinned verification board. Portable projects use their private records. Setup captures a new journal baseline before publishing instructions. Log the setup edits with `journal append` and repeat `setup --check` to clear these gaps. Existing approvals, attempts and task identities carry over.

Check mode writes nothing. Exit 0 means ready, 1 reports gaps and 2 signals a configuration or recovery error. Setup cannot attest to agent compliance or infer semantic progress from Markdown. Include instruction changes when selecting verification inputs. Restore prior user-owned text from backup or remove just the marked blocks to disable startup instructions.

## Change journal

Use the existing private store. The journal is optional and independent of source enrollment, repair authority and verification. Start once at the Git worktree root before editing. The initial index and worktree are the baseline, including existing edits. Default scope covers tracked and nonignored untracked files. Repeat `--include` to restrict to named files or directory trees and `--exclude` for exceptions. Exclusions win. Keep generated deliverables in scope. Name ignored deliverables explicitly in a change entry to include them in subsequent checks. Staging checks use Git’s configured normalization on this trusted checkout. Use ordinary files, a resolved index and an existing HEAD.

```sh
python3 -m dlc journal start demo/notes --repo "$REPO" --exclude dist
python3 -m dlc journal append demo/notes --by editor --event chg1 --file change.json
python3 -m dlc journal append demo/notes --by editor --event test1 --file result.json
python3 -m dlc journal append demo/notes --by editor --event learn1 --file lesson.json
python3 -m dlc journal check demo/notes
python3 -m dlc journal show demo/notes --markdown
```

Supply one JSON object per file in the order above. Record actual outcomes only. Omit `--markdown` for the machine-readable history.

```json
{"kind":"change","task":"T04","behavior":"save-once","paths":["drafts.py"],"symbols":["save"],"change":"Compare draft and version","why":"Retry duplicated the draft","check":"pending"}
{"kind":"result","change":"chg1","result":"passed","evidence":"macOS, verified candidate c4, run 31"}
{"kind":"lesson","change":"chg1","lesson":"Compare both draft and revision before writing. Preserve edits in the retry test.","applies":"save-once at c4","evidence":"test1"}
```

Use an empty symbols list for a manifest. Include old and new paths for moves. A change may reference `reverses` and a lesson may reference `supersedes`. Repeating an event with identical author and content returns its original capture. On a conflict reread the journal and reconcile first. Append after a logical edit on stable files. Check exits 1 with unresolved paths, 0 for matching coverage and 2 on error. Verify partial staging and declared reasons by inspection. A snapshot cannot reconstruct intermediate edits or prove the author's explanation. Keep Markdown exports and JSON inputs private, outside scratch and build inputs.

## Feature recovery

During execution approval, record a reference to the owner's delegation and the exact relative files for a single feature. Pass `--approval 'plan 7'` and repeat `--feature-path drafts.py` for each approved file at registration. Use a current runner throughout. Existing registrations keep the owner decision path. The designated reviewer checks the cause, scope, rollback, and retained evidence independently after a stop. The coordinator authenticates actors and validates the approval. The runner can enforce file membership and state transitions. Semantic scope and the merits of alternatives require independent judgment.

For a class 2 failure, prepare a reviewed proposal outside the checkout, for example `recovery.json` below.

```json
{"blockers":["duplicate delivery","edits share a draft"],"assumption":"time identifies retries","cause":"retry lost revision identity","options":["compare revisions","persist delivery receipts"],"selected":"compare revisions","rationale":"the revision already persists, avoiding migration","prevention":"replay two deliveries and one edit"}
```

```sh
python3 -m dlc review demo/notes save-once --expect "$VERSION" --by peer --feature recovery.json --evidence 'trace 8 shows both writes'
```

On acceptance the reviewer consumes the prior grant and the case enters `redesign_ready`. Use the new version and pass the selected strategy verbatim as `--why` for one supervised replacement. Both sides of a rename must be approved. A repeated failed patch or extra file ends recovery before acceptance. A hold revokes delegation. For system-wide changes, missing grants or revoked approval use `review --structural` followed by owner `authorize` as before. Decline an unsupported redesign. Existing time, token, verification and single replacement limits apply throughout.

## Type 1 source tracker

Choose the [portable record](WORKFLOW.md#type-1-coding) or this tracker as the sole source plan. Use a trusted current runner and one project ID. Never downgrade a tracked project, change IDs to bypass a hold or initialize a second store. Recover the authoritative record if a read fails or enrollment disappears. Enrollment adds the source record and a separate enrollment marker to the existing private database. A per-project file lock protects baseline registration. The coordinator attests scope, timing, evidence and authority. The runner cannot judge whether a symbol implements a requirement.

After design and execution approval, supply a JSON file like this. Use stable lowercase IDs and higher numbers for higher priority. Include all required files and wiring. Use `unknown: true` on an unmapped row. Keep explicitly approved parked IDs in tasks and list them under exclusions with an approval reference.

```json
{"revision":"r1","approval":"owner decision 12","exclusions":[],"tasks":[
  {"id":"save","owner":"alice","priority":2,"paths":["draft.py"],"tests":["test.py"],
   "wiring":"connect save","needs":[],"milestones":["handler"],"check":"reopen draft","next":"wire handler"}
]}
```

```sh
python3 -m dlc source enroll PROJECT --repo "$REPO" --file scope.json --event enroll1
python3 -m dlc progress PROJECT
python3 -m dlc source update PROJECT --file edit.json --expect VERSION --event edit1
python3 -m dlc next PROJECT
python3 -m dlc source assemble PROJECT --file candidate.json --expect VERSION --event assemble1
```

Use the latest source `version` for each change. Use a new stable event ID per event. Retry a lost response only with identical inputs and ID. The response reflects the latest revision. Read both statuses from that same record. During coding, `next` names the source edit, and `task` including `--fresh` is refused before tool or input preparation. Enrollment does not need build tools. Use the same repository as any existing supervised cases for this project.

Use one object per edit file. These examples are independent.

```json
{"id":"save","state":"in_progress","intervals":[[100,220],[200,240]],"next":"wire handler"}
```

- Provide trusted half-open active intervals in integer seconds on a common timeline or nonoverlapping explicit increments like `"seconds":60`. Exclude pauses. Omit unavailable timing. Keep a concrete next edit for 15 minutes and include `blocker` at 30. Change `owner` for a handoff.
- Use `{"id":"save","milestone":"handler","change":"connected save","ref":{"file":"draft.py","symbol":"save"}}`. A ref can instead contain a single `diff` or `revision`. For an action that failed, send `{"id":"save","failed":{"action":"map","inputs":"v1","evidence":"missing field"}}`. Use `propose` with the same fields before repeating. Honor `skip_repeat` until inputs or evidence change or you document a materially different `approach` inside `propose`. Renaming an action leaves it suppressed. Both readers carry an accepted replacement through handoff and restart, including ordinary work before a stall. Distinct planned parts can share a symbol if each has a distinct change description.
- Record `{"id":"save","state":"blocked","dependency":"schema","blocker":"missing version field"}`. A stalled row needs `{"id":"save","resume":{"evidence":"new schema"},"next":"map one field"}`. Use one of evidence, dependency or approach. The resume event ID becomes the attempt ID. Include it with every subsequent task update through the outcome, including a written delivery. For example, after event `edit1`, reserve one edit with `{"id":"save","attempt":"edit1","propose":{"action":"map","inputs":"v2","evidence":"new schema"}}`. A handoff such as `{"id":"save","attempt":"edit1","owner":"bob","intervals":[]}` preserves it. Only a matching failure, explicit `{"id":"save","attempt":"edit1","outcome":"no_movement","seconds":0}`, genuine milestone or written delivery closes it. Every failure retires earlier blocker evidence, including ordinary failures. Report the current blocker and dependency together to support a prerequisite request. A time entry alone leaves the attempt pending. Recover an unknown legacy outcome using the displayed attempt ID before another proposal. Identical event replay returns its original `receipt` alongside the live plan.
- Close with `{"id":"save","state":"written","paths":["draft.py"],"tests":["test.py"],"wiring":"connect save","shared":true,"change":"connected and covered save","ref":{"diff":"d1"}}`. Reopen removed work with `{"id":"save","state":"ready","reason":"missing handler"}`. To revise scope send `scope` containing the full new definition with a new revision, plus sibling `approval` and `reason` fields. Retain IDs and use exclusions to park work. Supply the new source edit in `next` for a reopened deliverable.
- Link a finding once with `{"finding":{"id":"save-once","impact":"duplicate drafts","owner":"alice","affected":["save"],"needs":[]}}`. List earlier prerequisite finding IDs in needs. Preserve attempts and details under the matching repair behavior. After assembly, resolve in order with `{"resolve":"save-once","evidence":"original and edits passed on c2"}`. A matching registered behavior must be verified or bound on the same repository. A revoked verdict or changed affected input reopens the finding and its dependents under their original IDs. Never claim resolution on a repeated failure.
- During coding only, if every remaining row is explicitly blocked on the same proven dependency, use an already registered supervised case on this repository. A stalled row still qualifies if it retains the explicit shared `dependency`. Blocker text alone is insufficient. Record `{"prerequisite":{"dependency":"schema","behavior":"save-once","evidence":"all callers require version","authorization":"owner decision 14","correction":"use version field","check":"original plus pinned preservation cases"}}`. The owner can use one bounded `run` or `codex` with the case version and exact correction as `--why`. Its existing fixed check set and budgets apply. A new source update expires the grant. Return immediately to coding. If no suitable pinned case exists, report the blocker.

Assemble a reliable, nonempty, fully written scope with `{"candidate":"c1"}`. Assembly fingerprints required paths, tests and optional per-task `config` paths. Declare all relevant dependencies, including configuration files and prerequisites. Apply authorized verified repairs, include every patched path in the declared scope and reassemble changed files under a new candidate before resolving. The controller compares those files against the replayed verified patch. Tracked inputs must still match assembly on cold runs, cache hits and diagnostics. Pin the [trusted verification plan](#build-and-test-plans) for the same project and repository in `new` mode with `--candidate c1` (use the actual current reference). Add `--expect PLAN_VERSION` when replacing a pin. Missing tools or a missing pin block verification without losing written credit. Use the top-level `plan` value as the replacement version even when the candidate has changed. Read `board` for verification task details and `complete` for the full task. This does not authorize release.

### Verify assembled repairs

A resolution note can reuse a standalone supervised result only when the verified change, runtime and declared inputs match, including file permissions. Git patch inclusion checks the executable bit. Reuse also requires proof of the full read, write and execute permissions. If the interpreter changes, request verification on the new runtime. Damaged logs, missing patches and revoked verdicts reopen linked findings. Changed configuration, uncertain equivalence or multiple fixes to one file require explicit verification. After applying the authorized edits and assembling `c2`, the designated reviewer requests the original and preservation checks for each affected behavior.

```bash
python3 -m dlc source verify PROJECT --by REVIEWER --expect VERSION --candidate c2 --finding save-once
python3 -m dlc source verify PROJECT --by REVIEWER --expect VERSION --candidate c2 --finding left --finding right
```

Choose one request for the affected set. The second example requires both fixes at the same base with a common reviewer and a common owner who can reconcile a lost supervisor. The controller reconstructs them in isolation, checks inclusion and runs each check set on the same copied assembly. A conflict or unexplained difference requires reconciliation. All results must pass together to resolve the findings. The controller charges elapsed verification time against each existing wall budget. It grants no repair, merge or release authority. Use `status` and `history` for updated case versions. Check the returned `status` even on exit 0. An identical request joins a running claim or returns the retained verdict. After restoring the exact previously verified assembly under its original reference, request the same findings with the current source version. Intact proof, authority and unchanged prerequisites let the controller restore the links together without launching checks or charging again. A failure or stale result exits 1 and refusal exits 2.

If a supervisor disappears, stop and inspect `validations` in progress. Once the process is proven stopped, the common case owner can run `python3 -m dlc source reconcile PROJECT --by OWNER --expect VERSION --candidate c2 --validation ID --evidence TEXT`. A live lease blocks reconciliation. The lost result consumes the reserved time and remains unknown. Do not retry the same request. Escalate changed evidence or a new candidate to the reviewer.

During coding, both readers use the plan only. After assembly they check linked proof. For repository-wide tasks a `recorded` board entry reports the saved outcome for the pinned snapshot. Only an explicit task request compares the entire checkout for reuse. Direct shell work and undeclared inputs remain outside these guarantees.

## Build and test plans

Use this path for repeatable offline builds and tests. The coordinator pins reviewed tasks from outside the checkout. Each request names one task. The runner checks the current files and stored evidence before deciding whether to launch it. The repair controller independently runs its own mandatory verification.

### Five-minute trial

From a trusted controller checkout, run either `python3 -B -m tests.speed_demo` or `python3 -B -m tests.speed_demo --existing`. Both clean up after themselves. To inspect the plan and make a change in a disposable directory, use the following Bash block.

```bash
set -eu
lab=$(cd "$(mktemp -d)" && pwd -P)
python3 -B -m tests.speed_demo --keep "$lab/trial"
export DLC_STATE="$lab/trial/state"
cat "$lab/trial/plan.json"
python3 -B -m dlc next demo/notes
printf '\n# New candidate\n' >> "$lab/trial/source/draft.py"
python3 -B -m dlc next demo/notes
for task in flow build focus full; do
  python3 -B -m dlc task demo/notes "$task"
done
python3 -B -m dlc task demo/notes full
cat "$lab/trial/launches"
```

The first `next` reports `complete: true`. After the edit, start with `flow`. The last full request reports `cached: true` and adds no line to the launch log. The trial's counter is test instrumentation in its own private directory.

### Pin a trusted plan

On a new runner use `init` once as described [above](#set-up-the-authoritative-runner). Choose one stable project ID and a source directory separate from the store. A Git checkout is optional. Keep the reviewed JSON file outside both. For example, from the controller root with the three paths set in your shell, run the following commands.

```bash
python3 -m dlc plan demo/notes --repo "$SOURCE" --file "$PLAN"
python3 -m dlc next demo/notes
python3 -m dlc task demo/notes open
```

This example assumes the project supplies `check.py` and the named inputs. The trial above creates a complete runnable plan and program.

```json
{
  "mode": "new",
  "runtime": "python-stdlib-v1",
  "tasks": [
    {"id": "open", "kind": "flow", "argv": ["python3", "-B", "check.py", "open"], "inputs": ["check.py", "src"], "seconds": 10},
    {"id": "compile", "kind": "build", "argv": ["python3", "-B", "check.py", "build"], "inputs": ["check.py", "src", "settings.json"], "outputs": ["dist/app.pyc"], "seconds": 30},
    {"id": "save", "kind": "focus", "argv": ["python3", "-B", "check.py", "save"], "inputs": ["check.py"], "needs": ["compile"], "seconds": 10},
    {"id": "suite", "kind": "full", "argv": ["python3", "-B", "check.py", "all"], "inputs": ["."], "seconds": 90}
  ]
}
```

- A plan holds 3 to 100 ordered tasks in at most 64 KiB. Use stable lowercase IDs. Supply literal `argv` with an installed executable, explicit file or directory inputs, and a positive `seconds` limit up to 86400. Use a nonempty `runtime` label for the pinned toolchain and configuration.
- For `new`, start with a `flow` exercising one user action. For `existing`, start with a `baseline` pinned against the original inputs before edits. Exit zero means success. Only a baseline can declare `"expect": 10` to capture an expected product mismatch. A successful baseline remains historical evidence after edits. A new-product flow must still pass on its current inputs.
- The first task precedes every other task. Add builds and at least one `focus`. List earlier IDs under `needs` for additional dependencies. Finish with one `full` task. It automatically requires every earlier task, including independent checks. Run each ready ID explicitly. The runner never launches a chain behind your back.
- Only builds declare `outputs`. Each must produce one or more nonempty regular files at unique relative paths in scratch. The runner stores validated copies, then supplies copies to dependent tasks at the same paths. A source file cannot be an output or its parent directory.
- Plan changes require the current `plan` value from `next`. Review the new file and repeat `plan` with `--expect PLAN_VERSION`. The project keeps its source location, mode, task IDs and task types. Equivalent commands with the same inputs and outputs cannot move to another ID. Reordering paths or adjusting a later timeout preserves previous outcomes and retry limits.
- For existing work the entire baseline task and runtime are immutable. Later task edits keep the original evidence even if a baseline file has since moved. New-product runtime revisions invalidate affected results. Editing the JSON on disk alone changes nothing.

### Run, reuse and recover

`next PROJECT` returns each task's state and evidence, ready IDs in `next`, a summary and a `complete` flag for the full task. An empty list can mean busy, blocked or complete. Read the reasons. If another terminal owns a claim, choose independent work or await its handoff. A short SQLite transaction reserves the task before launch, even across different source versions. A per-run lease distinguishes a live process from a lost claim.

`task PROJECT ID` exits 0 for a verified or reused success, 1 for an executed task without a passing outcome, and 2 for refusal. Check `cached`, `key`, the run `id`, `argv` and `elapsed_ms`. A hit returns the original run duration. Inspect `$DLC_STATE/ID/task.out`, `task.err` and build files under `files/`. Keep these private. Restoring a past input also restores its past failure history.

For a failed check, timeout, restored stale input or a passing focused check that needs a diagnostic, provide a JSON file up to 4096 bytes containing new evidence. For example, record `{"question":"Was the fixture locked?","observation":"The previous worker released the fixture after the failed run."}` and use `python3 -m dlc task demo/notes save --fresh "$EVIDENCE"`. One fresh invocation is allowed per task fingerprint under the plan's time limit. The observation must be new for that task. The coordinator must verify the claim.

Defer diagnostics while a dependent task is running. Passing full tasks cannot be forced to repeat. A lost or interrupted invocation remains unknown and cannot be retried on that fingerprint, even with `--fresh`. Inspect the process and evidence before changing inputs.

### What a match covers

The runner hashes declared source names, bytes and file modes, the actual command and executable bytes, search path, platform, runtime and required build artifacts. Declared directories include untracked, ignored and dirty files recursively. `.` selects the tree except root Git metadata. Avoid secrets, symlinks, special files and nested repositories.

A prerequisite must pass before work starts. For ordinary tasks, only prerequisites that supply build files contribute their fingerprints and output hashes to the match. For example, if an unrelated flow input changes, run the flow again. When it passes, matching builds remain reusable and unchanged failures remain blocked. The full task also includes the current identities of all earlier tasks. A new execution ID alone does not change the candidate.

The runner validates earlier logs and output hashes, copies selected files into a fresh temporary directory on a miss, and checks the inputs again before accepting the result. A mid-run change makes the result stale. Within a single decision it shares matching file digests across overlapping declarations. Every new decision and post-run scan starts fresh.

Each preflight scan has its own task time limit before a claim. After reservation, copying, the command and final validation share one deadline. The supervisor enforces command timeouts. Directory walks and file transfers check the clock between entries and at most 1 MiB of data at a time. A blocking filesystem operation, process cleanup, database wait or evidence write can extend elapsed time. The limit is not an upper bound on total CLI latency.

Use deterministic, trusted tools only. Supply configuration, scripts, fixtures and lockfiles under `inputs`. Pin transitive tools and installed packages on the runner. The controller cannot discover undeclared external reads, toolchain drift behind the same runtime label, service state or nondeterminism. The clean environment and private working directory are not an OS sandbox. Keep arbitrary shell commands, editors, network calls, deployments and other side effects outside this facility. It confers no approval to act. Mandatory repair checks, reviewer decisions, integration checks and the exact GitHub gate remain separate and fresh.

## Commands and results

Each repair command below starts with `python3 -m dlc COMMAND PROJECT BEHAVIOR`. Use `--help` for exact options. Read `status` and `history` before a handoff. Supply the returned **version** verbatim as `--expect VERSION` on every subsequent operation except those reads. Each change returns a new version. A stale version, duplicate completion or wrong phase fails closed. Do not automate a blind retry with a fresh version.

| Command | Additional arguments | Effect |
| --- | --- | --- |
| `status` | none | Current phase, base, budget, owner, next action and most recent evidence IDs |
| `history` | none | Ordered events, hypotheses, evidence, recorded decisions and check outcomes |
| `run` | `--by ID --why TEXT -- COMMAND ARG ...` | One coding process with literal arguments in scratch. Supply an absolute editor path or an executable on PATH. |
| `codex` | `--by ID --why TEXT --home DIR --prompt TEXT` | One supervised Codex exec turn with a reviewed hook |
| `diagnose` | `--by ID --why QUESTION` | Reproduce with the fixed checks on the base. Reuse an existing answer for an identical question on the same failure. No editor or repair credit. |
| `evidence` | `--by ID --trace FILE --challenge TEXT` | After the first failed repair and a successful reproduction, record a fresh observation and the challenged assumption. The next hypothesis must differ. |
| `finding` | `--by REVIEWER --id STABLE_ID --evidence TEXT` | Record a review defect at baseline or on a candidate. A repeat on a later candidate halts patching. A duplicate for the same candidate is refused. A finding on a verified change revokes it. |
| `hold` | `--by OWNER_OR_REVIEWER --evidence TEXT` | Halt early for serious harm or structural evidence. Revoke an idle verdict or unused scope and require independent review. A used redesign goes terminal. |
| `review` | `--by REVIEWER --structural CAUSE --evidence TEXT` | Confirm a structural cause after a stop. For preapproved feature scope use `--feature FILE` instead of `--structural CAUSE`. Use `--decline` instead of `--structural CAUSE` to close without a redesign. |
| `authorize` | `--by OWNER --scope TEXT --evidence TEXT` | Authorize exactly one design replacement after structural review. Use `--decline` instead of `--scope TEXT` to stop. |
| `reconcile` | `--by OWNER --evidence TEXT` | Resolve a known no-change pause or account for a lost invocation after its lease is free. |
| `export` | none | Write only the verified binary-capable patch to stdout. Redirect to a new file and inspect before applying. |
| `bind` | `--by REVIEWER --head SHA --evidence TEXT` | Record independent review of the exact verified tree in a single commit directly on the pinned base. |
| `recheck` | `--by REVIEWER --base NEW_SHA` | Replay the identical patch on a descendant and rerun all checks without an editor. |
| `gate` | `--head SHA --base SHA` or `--github-event FILE` | Return the authoritative verdict for this version and reviewed revision. |

JSON goes to stdout except for patch export. Escalation notices go to stderr. Exit **0** means the requested control completed or a candidate verified. Exit **1** means the supervised operation did not verify. Exit **2** means refusal or error. A successful diagnostic exits **3** so it cannot turn an acceptance job green. On malformed input, missing JSON, a crash or a lost response, stop and read the authoritative state.

### One reviewed local patch

The coordinator first runs `python3 -m dlc status demo/notes save-once`. Stop if the behavior is blocked. For a ready repair, inspect **one** trusted proposal stored outside scratch, confirm its scope and keep its reviewed contents fixed. Use the exact status version, a distinct worker ID and one hypothesis.

```bash
absolute_patch="$HOME/proposals/save-once.patch"
python3 -m dlc run demo/notes save-once --expect "$version" --by patch-worker \
  --why "match draft and version" -- git apply --whitespace=error "$absolute_patch"
```

Use the returned verified version for `export`. Inspect the exported patch and check evidence, obtain independent review and commit only with authorization. This route supervises application and verification. It cannot meter model work done elsewhere. Plain Git supplies no usage stream, so use it only on a record without a token cap. Keep existing limits and sandbox settings intact.

### Stops and budgets

- Only a changed candidate with a product verdict spends a repair and its hypothesis. Original and preserved checks run together even after a mismatch. The controller detects a pass/fail reversal and reversal back across check IDs, starting with the baseline. A second product failure, alternating regression or returning finding requires independent review. The reviewer can append distinct findings during `review_required` without changing the stop reason, failure count or permissions. No third patch can start.
- Supply a regular UTF-8 trace file of 1 to 65,536 bytes. Pipes and symbolic links are refused. Write the observation after the failed product check or the reviewer finding that rejected a verified, bound or rechecked candidate. Additional findings and diagnostics leave this cutoff unchanged. The runner rejects copies of retained outputs, including earlier diagnostics, rechecks and patches. The reviewer judges relevance and cause.
- After delegated feature review or `review` and `authorize`, the next `run` or `codex` spends the sole redesign. A failed, interrupted or rejected replacement ends autonomous repair, even for a setup failure.
- A known no-op or confirmed setup failure on an ordinary repair pauses the behavior while budget remains. The owner must inspect the evidence and reconcile. The intended hypothesis can then be reused. Diagnostics and confirmed nonlaunches spend elapsed time and zero coding tokens. An editor that actually starts must report usage when metering is required, even for a no-op. Missing or uncertain usage after launch consumes the remaining configured allowance and stops the behavior.
- A missing result, uncertain editor outcome, invalid check or exhausted budget cannot grant another attempt. Investigate a live or orphaned reservation using `status`, its scratch path and the process evidence. Never signal a stored PID. Reconciliation refuses a held lease. For a lost result it charges the reserved time and unresolved token allowance and closes the behavior. Inspect orphaned temporary files manually after a hard crash.
- `--seconds` defaults to 300 per invocation. `--wall` defaults to four times that in total after registration. The baseline has its own single invocation limit. Setup, coding, replay and checks spend elapsed time. Waiting between commands costs nothing. The deadline uses a monotonic clock with a final expiry check. Process startup, cleanup, file I/O and recording the verdict can add latency. A group leader reserves the process group before each editor or check starts. A separate watchdog holds the lease and can stop that group on timeout or supervisor loss. It reports success over a private socket only after signaling the group. If the supervisor receives no confirmation, it takes responsibility for stopping the group. Startup waits at most one second for readiness. Detached descendants that deliberately leave the group need OS containment.
- `--tokens N` caps aggregate coding usage. Codex always requires JSONL. With a cap, a generic editor must also supply a trusted compatible stream on stdout. Use a trusted adapter when necessary. Each line is a JSON object with a `type`. Require one final newline-terminated `turn.completed` with nonnegative integer `usage.input_tokens` and `usage.output_tokens` and a positive sum. Cached input is included once. Invalid, duplicate or missing usage fails closed. The supervisor stops on an observed overrun. An entire turn can be spent before the provider reports usage. This is a turn-level limit, with no per-token cutoff or independent billing verification.
- Each stream is bounded to 4 MiB. Inspect `$DLC_STATE/ID/` for stdout, stderr and any `candidate.diff`. Failed diffs are diagnostic only. Use `export` for integration. Evidence hashes and the checked tree are recorded outside scratch. Keep logs private and free of secrets.

## Codex setup

Use an already authorized **dedicated** Codex home outside the repository and store. Review its settings, tools and authentication separately. From the trusted controller directory, generate the exact [Codex hooks configuration](https://developers.openai.com/codex/hooks/) for that runner. This example refuses to overwrite existing hooks.

```bash
profile="$HOME/.codex-dlc"
( set -C; python3 -m dlc hook-config > "$profile/hooks.json" )
```

Inspect the generated command. In local Codex using that profile, review and trust it via `/hooks`. Regenerate and review after moving the interpreter, controller or store. Do not bypass hook trust. With the current version in `$version`, launch from the Orca terminal when a model call is authorized.

```bash
python3 -m dlc codex demo/notes save-once --expect "$version" --by editor \
  --why "deduplicate by draft version" --home "$profile" \
  --prompt "Fix duplicate saves without dropping separate edits."
```

The launcher uses [noninteractive Codex](https://developers.openai.com/codex/noninteractive/) with JSONL, ephemeral sessions, workspace-write, subagents disabled and no Git requirement in scratch. Use a build supporting the flags in [the launcher](https://github.com/htooayelwinict/lewis-ai-dlc/blob/v1.7/dlc/runner.py). Local flag checks used Codex CLI 0.179.0. Provide any required authentication through the approved profile. The controller strips inherited environment secrets. Model use can require network and incur costs. The hook itself makes no network or model calls.

`hook-config` emits one synchronous catch-all `PreToolUse` handler. The runner supplies `DLC_PROJECT`, `DLC_BEHAVIOR` and `DLC_RUN`. The handler validates the live record, lease, deadline and scratch directory before atomically claiming one `apply_patch` call, which can cover multiple files. Shell access is limited to literal `pwd`, `ls`, `ls -l`, `ls -la` and `cat`, `head`, `tail` or `wc -l` with one simple relative file. It denies other local model tools, MCP calls and unrecognized inputs. Direct `hook` reads the same event on stdin. Denials return structured JSON and exit 2 with a reason on stderr. Missing or stale configuration blocks launch. A change without a recorded claim cannot verify.

## Trusted GitHub merge check

Keep the trusted gate separate from the public [CI workflow](https://github.com/htooayelwinict/lewis-ai-dlc/blob/v1.7/.github/workflows/ci.yml). CI runs this repository's offline tests on a [hosted arm64 runner](https://docs.github.com/en/actions/reference/runners/github-hosted-runners) with read-only contents access and [pinned checkout](https://github.com/actions/checkout/commit/de0fac2e4500dabe0009e67214ff5f5447ce83dd) without persisted credentials. It never receives the authoritative store or runner secrets.

Binding, export and gating check evidence outside the database transaction. Each operation confirms the expected version again before recording or returning a verdict. A concurrent hold or other state change invalidates the pending operation.

1. Export and independently review the exact patch. After an authorized integration step, make the commit object available in the registered runner repository. The reviewer binds its full lowercase SHA. The runner checks the object type, single parent, tree, recorded tests and evidence. Another commit with the same tree still needs its own verification and binding.
2. On a trusted runner, use an independently obtained current GitHub pull request event for the open PR. Set the project, behavior, expected bound version and event path from trusted coordination. Never read these from the PR tree or run PR code in this check. Use a trusted installed copy of the controller and an isolated local repository containing the objects. The check reads Git metadata only.

```bash
python3 -m dlc bind demo/notes save-once --expect "$verified_version" \
  --by peer --head "$reviewed_head" --evidence "Reviewed both save paths at this commit"

# In the existing trusted check, using the version returned by bind
python3 -m dlc gate demo/notes save-once --expect "$bound_version" \
  --github-event "$GITHUB_EVENT_PATH"
```

Require both exit 0 and `allowed: true` in the JSON, tied to the returned head, base, tree and version. For several affected behaviors require every trusted mapping to pass. Recheck the current PR head and base immediately before merging. The direct `--head` and `--base` form takes the same full IDs from a trusted caller. This interface does not authenticate an event file, post a status, install a GitHub App or configure branch settings. Never run a privileged PR workflow, accept a PR-provided green file or give an untrusted job runner access.

If parallel work advances the base, the reviewer can use `recheck` once the new objects are available.

```bash
python3 -m dlc recheck demo/notes save-once --expect "$bound_version" \
  --by peer --base "$new_base"
```

This invalidates the old binding, checks ancestry, reproduces the original failure with preservation intact, applies the unchanged accepted patch and requires every check to pass. It spends remaining wall time and preserves token use, prior failures, redesign history and roles. Success requires a new review and `bind` on the integrated head. A conflict, changed baseline, regression or indeterminate replay stops autonomous changes. Hand the base IDs, candidate and logs to the owner.

## Trust boundary

The coordinator authenticates people, restricts access to the trusted runner and assigns stable IDs. Actor labels alone cannot authenticate a person. The store checks the assigned roles and rejects reviewer-authored repairs. SQLite transactions, version checks and hashes detect conflicting operations and damaged records. They cannot protect against a malicious administrator, database rollback, a deliberately renamed behavior or a second independent store.

The supervisor owns the launch limit even when hooks fail. It checks out tracked files using a private Git index and local object reads. It captures changes including untracked and ignored files, reconstructs the patch in a clean directory and runs the fixed checks there. Use ordinary files only. Symlinks, submodules and project `.codex` settings are unsupported. Keep generated artifacts and sensitive data out of scratch. A command can perform many internal actions. Count one supervised invocation as at most one candidate.

**An arbitrary command running as the same OS user is not a security sandbox.** A process can access absolute paths, escape its process group, lie about usage or run other programs. Hooks also have coverage gaps. Use only trusted commands and projects here. For untrusted code use a separate, confined execution environment with no credentials, external network, runner state or active checkout access. Give the trusted supervisor only a candidate to check under the appropriate isolation.

## Local verification and timing

```bash
python3 -B -m unittest discover -v
python3 -B -m tests.benchmark --samples 30
```

The speed trial counts real command starts in a separate file and measures four fresh task requests per pass. One Linux arm64 run with Python 3.12.3 produced these observations. They include CLI startup and validation and exclude plan registration. The existing-work trial changes a fixture filename after the baseline.

| Trial | Cold launches | Repeat launches | Cold ms | Repeat ms |
| --- | ---: | ---: | ---: | ---: |
| New flow | 4 | 0 | 676.56 | 258.99 |
| Existing baseline | 4 | 0 | 657.01 | 243.67 |

These are individual local observations. The separate repair benchmark runs fresh CLI processes and the generated hook through a shell. It pairs the same one-file editor and two Python checks with and without supervision. Direct runs start with the file already available. Supervised runs include ledger operations, scratch creation, process management, Git replay, checks, evidence and cleanup. Registration, model time and queueing are excluded. Overhead is measured per pair.

An earlier v1.3 run of 30 pairs on Linux arm64, Python 3.12.3 and Git 2.43.0 produced these medians and nearest-rank p95 values. Small samples on this fixture are directional.

| Operation | p50 ms | p95 ms |
| --- | ---: | ---: |
| Single original check | 22.15 | 26.45 |
| Single preservation check | 21.79 | 24.70 |
| Editor alone | 21.24 | 24.66 |
| Hook allowing a read | 28.75 | 30.44 |
| Hook denying a shell write | 28.11 | 31.15 |
| CLI status | 50.68 | 54.03 |
| Direct editor and both checks | 65.66 | 71.34 |
| Supervised CLI run | 202.85 | 216.58 |
| Paired extra time | 136.94 | 151.35 |
