"""One coordinator-attested Type 1 source plan per project, independent of tools."""

import fcntl
import json
import os
import time
import uuid
from contextlib import contextmanager
from graphlib import CycleError, TopologicalSorter
from pathlib import Path

from .ledger import Refused, database, digest, encode, identifier, private, read, require
from .policy import note
from .tasks import relative, sources


@contextmanager
def registration_guard(root, project, registering=False):
    """A baseline runs before a case exists. Exclude source writes across that gap."""
    private(root, True)
    path = root / ("registration-" + digest(project.encode()))
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_CREAT | os.O_NOFOLLOW, 0o600), "rb") as lock:
        private(path)
        try:
            mode = fcntl.LOCK_EX if registering else fcntl.LOCK_SH
            fcntl.flock(lock, mode | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise Refused("registration or source update active") from exc
        yield


def load(db, project):
    # Keep an independent enrollment marker even before a speed plan exists.
    tables = db.execute("SELECT name FROM sqlite_master WHERE type='table' "
                        "AND name IN ('source', 'source_projects')").fetchall()
    if not tables:
        return None
    require(len(tables) == 2, "recover authoritative source tables")
    enrolled = db.execute("SELECT 1 FROM source_projects WHERE project=?", (project,)).fetchone()
    row = db.execute("SELECT checksum,body FROM source WHERE project=?", (project,)).fetchone()
    require(bool(row) == bool(enrolled), "missing source state, recover authoritative record")
    if row is None:
        return None
    require(digest(row[1]) == row[0], "damaged source record, recover authoritative state")
    record = json.loads(row[1])
    require(record["project"] == project and record["version"], "wrong source record")
    for row in record["tasks"].values():
        if row.get("retry") and not row.get("attempt"):
            attempt = "legacy-" + record["version"]
            row.update(attempt=attempt, awaiting="outcome unknown")
            row.setdefault("attempts", {})[attempt] = dict(reason="legacy", proposal=row.get("proposal"))
    refresh_queue(db, record)
    return record


def repair_case(db, project, name):
    pair = (project, name)
    if db.execute("SELECT 1 FROM cases WHERE project=? AND behavior=?", pair).fetchone():
        return read(db, pair)
    return None, None


def refresh_queue(db, record, changed=()):
    """Derive live blockers on every read. Persist history on the next source write."""
    queue = record["queue"]
    invalid = set(changed)
    for name, issue in queue.items():
        if issue.get("validation"):
            group = record["validations"][issue["validation"]]["names"]
            if any(n in invalid or queue[n].get("validation") != issue["validation"] for n in group):
                invalid.update(group)
    for name in queue_order(queue):
        issue = queue[name]
        if not issue.get("resolution"):
            continue
        if db is None:
            valid = True
            case = None
        else:
            _, case = repair_case(db, record["project"], name)
            valid = "verified_case" not in issue and not case
        if case:
            valid = (case["phase"] in ("verified", "bound")
                     and case["policy"]["repo"] == record["repo"]
                     and issue.get("attempt") == case["last_result"]["id"])
        if (not valid or name in invalid or
                any(not queue[n].get("resolution") for n in issue["needs"])):
            fields = ("resolution", "candidate", "verified_case", "attempt", "patch_paths", "inputs", "validation", "proof")
            issue.setdefault("history", []).append({k: issue.pop(k) for k in fields if k in issue})
            if issue["history"][-1].get("validation") and name not in invalid:
                # An invalid member withdraws the entire combined verdict, including earlier siblings.
                return refresh_queue(db, record, invalid | {name})


def checked(root, project, *, assembling=False):
    """Check retained bytes outside SQLite. Recheck the linked versions on admission."""
    from . import runner
    with database(root) as db:
        record = load(db, project)
        if not record or not (record["candidate"] or assembling):
            return record, {}
        cases = {k: read(db, (project, k)) for k, issue in record["queue"].items()
                 if issue.get("resolution") and issue.get("verified_case")}
    invalid = set()
    runtime = runner.runtime() if cases else None
    for name, (_, case) in cases.items():
        issue = record["queue"][name]
        try:
            runner.verified(root, case)
            require(issue.get("proof") == identity(case, runtime), "changed verification inputs")
            if not issue.get("validation"):
                require(case["last_result"].get("permissions"), "unproven standalone permissions")
            else:
                claim = record["validations"][issue["validation"]]
                require(claim["status"] == "passed", "incomplete validation")
                runner.check_validation(root, claim, name, case)
        except (Refused, OSError, KeyError, TypeError):
            invalid.add(name)
    refresh_queue(None, record, invalid)
    # Only surviving resolutions are live dependencies. Reopened cases have
    # their own version checks when a reviewer reserves a new validation.
    return record, {k: v for k, (v, _) in cases.items() if record["queue"][k].get("resolution")}


def linked_versions(db, project, versions):
    return all(repair_case(db, project, k)[0] == version for k, version in versions.items())


def queue_order(queue):
    # Canonical JSON reorders keys. Keep receipts and subsequent reads identical.
    return TopologicalSorter({k: sorted(queue[k]["needs"]) for k in sorted(queue)}).static_order()


def save(db, record, event=None, fingerprint=None, data=None):
    record["version"] = uuid.uuid4().hex
    if event:
        row = record["tasks"].get(data.get("id"), {})
        receipt = dict(event=event, version=record["version"], id=row.get("id"),
                       state=row.get("state"), seconds=row.get("seconds"),
                       attempt=data.get("attempt", row.get("attempt")))
        record["receipt"] = receipt
        record["events"][event] = dict(fingerprint=fingerprint, receipt=receipt)
    for grant in record["exceptions"]:
        if "attempt" not in grant and "version" in grant:
            grant["expired"] = True
        grant.setdefault("version", record["version"])
    body = encode(record)
    db.execute("INSERT OR REPLACE INTO source VALUES (?,?,?)", (record["project"], digest(body), body))


def strings(values):
    require(isinstance(values, list) and all(note(v) == v for v in values)
            and len(set(values)) == len(values), "expected distinct nonempty strings")
    return values


def set_scope(record, spec, reason, approval):
    revision = note(spec["revision"])
    require(set(spec) == {"revision", "tasks", "exclusions"} and isinstance(spec["tasks"], list)
            and all(c["revision"] != revision for c in record["changes"]), "supply a new scope revision")
    parked = set(strings(spec["exclusions"]))
    previous = record["tasks"]
    rows = {}
    for definition in spec["tasks"]:
        name = identifier(definition["id"])
        required = {"id", "needs", "owner", "priority", "paths", "tests", "wiring",
                    "milestones", "check", "next"}
        require(name not in rows and required <= definition.keys() <= required | {"unknown", "config"},
                "duplicate ID or invalid source fields")
        for field in ("owner", "wiring", "check", "next"):
            note(definition[field])
        for field in ("needs", "paths", "tests", "milestones"):
            strings(definition[field])
        require(definition["paths"] and type(definition["priority"]) is int
                and type(definition.get("unknown", False)) is bool, "invalid paths, priority or unknown")
        definition = dict(definition, config=strings(definition.get("config", [])))
        for path in definition["paths"] + definition["tests"] + definition["config"]:
            relative(path)
        old = previous.get(name)
        row = dict(old or dict(state="ready", seconds=None, intervals=[], done=[], failures=[], resumes=[]))
        # A plan revision cannot replace an existing clock, handoff or stall.
        if old:
            definition = dict(definition, owner=old["owner"])
            if old["state"] != "written":
                definition["next"] = old["next"]
            if any(old.get(k, []) != definition[k] for k in ("paths", "tests", "config", "wiring", "needs", "milestones")):
                row["done"] = []
                if row["state"] == "written":
                    row["state"] = "ready"
        row.update(definition, unknown=definition.get("unknown", False))
        if row["unknown"] and row["state"] == "written":
            row["state"] = "ready"
        if row["state"] == "written":
            row["next"] = row["check"]
        rows[name] = row
    require(previous.keys() <= rows.keys() and parked <= rows.keys(), "retain IDs and park exclusions")
    for name, row in rows.items():
        require(set(row["needs"]) <= rows.keys() and
                (name in parked or parked.isdisjoint(row["needs"])), "unknown or parked prerequisite")
    try:
        list(TopologicalSorter({k: r["needs"] for k, r in rows.items()}).static_order())
    except CycleError as exc:
        raise Refused("cyclic source dependencies") from exc
    record["changes"].append(dict(revision=revision, reason=note(reason), approval=note(approval),
                                  old=len(previous) - len(record["exclusions"]), new=len(rows) - len(parked),
                                  exclusions=sorted(parked)))
    record.update(revision=revision, tasks=rows, exclusions=sorted(parked), candidate=None, unlocked=[])


def change(root, project, operation, event, expected, data, repo=None):
    """Serialize edits and retries. A replay returns the latest authoritative revision."""
    event = identifier(event)
    require(isinstance(data, dict), "expected a source object")
    if operation == "enroll":
        repo = repo.resolve(strict=True)
        require(repo.is_dir() and not repo.is_relative_to(root) and not root.is_relative_to(repo),
                "separate repository and state")
    previous, versions = checked(root, project, assembling=operation == "assemble")
    manifest = proof = None
    if operation == "assemble" or (operation == "update" and "resolve" in data):
        # Inspect files only after a reliable, nonempty scope is fully written.
        with database(root) as db:
            require(previous, "enroll source first")
            if event not in previous["events"]:
                require(previous["version"] == expected, "stale source version")
                view = snapshot(previous)
                require(view["total"] and view["written"] == view["total"], "incomplete source")
                if operation == "update":
                    require(previous["candidate"], "assemble before resolving")
                    version, case = repair_case(db, project, data["resolve"])
        if event not in previous["events"]:
            files = capture(previous)
            manifest = digest(encode(files))
            if operation == "assemble":
                changed = {key for key, issue in previous["queue"].items()
                           if issue.get("resolution") and issue.get("inputs") !=
                           issue_inputs(previous, issue, files, issue.get("patch_paths", []))}
            else:
                require(manifest == previous["manifest"], "source changed, reassemble before resolving")
                issue = previous["queue"][data["resolve"]]
                paths, identity_key = verified_paths(root, previous, case, issue) if case else ([], None)
                proof = (version, paths, issue_inputs(previous, issue, files, paths), identity_key)
    fingerprint = digest(encode([operation, expected, data, str(repo)]))
    with registration_guard(root, project), database(root, True) as db:
        record = load(db, project)
        if record and previous and previous["version"] == record["version"]:
            require(linked_versions(db, project, versions), "linked proof changed")
            refresh_queue(db, record, snapshot(previous)["queued"])
        if record and event in record["events"]:
            stored = record["events"][event]
            if isinstance(stored, dict):
                record["receipt"] = stored["receipt"]
                stored = stored["fingerprint"]
            require(stored == fingerprint, "event reused with different inputs")
            return record
        guard_jobs(db, root, project, record, repo)
        if operation == "enroll":
            require(record is None and expected is None, "already enrolled")
            db.execute("CREATE TABLE IF NOT EXISTS source "
                       "(project TEXT PRIMARY KEY, checksum TEXT NOT NULL, body BLOB NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS source_projects (project TEXT PRIMARY KEY)")
            db.execute("INSERT INTO source_projects VALUES (?)", (project,))
            record = dict(project=project, repo=str(repo), tasks={}, events={}, changes=[], exclusions=[],
                          candidate=None, queue={}, last=None, streak=0, unlocked=[], exceptions=[])
            scope = {k: v for k, v in data.items() if k != "approval"}
            require(not data["exclusions"] or "approval" in data, "approve exclusions")
            set_scope(record, scope, "initial scope", data.get("approval", "approved enrollment"))
        else:
            require(record and record["version"] == expected, "stale source version, read progress")
            if operation == "assemble":
                require(set(data) == {"candidate"} and manifest, "record the shared candidate")
                candidate = note(data["candidate"])
                old = record.setdefault("manifests", {}).setdefault(candidate, manifest)
                require(old == manifest, "use a new candidate reference for changed source")
                record.update(candidate=candidate, manifest=manifest, files=files)
                refresh_queue(db, record, changed)
            elif operation == "update" and "scope" in data:
                require(set(data) == {"scope", "reason", "approval"}, "supply reason and approval")
                set_scope(record, data["scope"], data["reason"], data["approval"])
            else:
                apply(db, record, operation, data, proof, event)
        save(db, record, event, fingerprint, data)
        return record


def common_blocker(record, grant, case):
    from .policy import remaining
    remaining_rows = [record["tasks"][k] for k, v in states(record).items() if v not in ("written", "parked")]
    require(remaining_rows and all(r["state"] in ("blocked", "stalled") and not r["unknown"]
                                   and not r.get("attempt") and r.get("blocker")
                                   and r.get("dependency") == grant["dependency"] for r in remaining_rows),
            "prove one common blocker")
    wall, tokens = remaining(case)
    require(case["policy"]["repo"] == record["repo"] and case["policy"]["checks"]
            and case["phase"] in {"ready", "redesign_ready"} and wall > 0 and (tokens is None or tokens > 0)
            and not any(g["behavior"] == grant["behavior"] and g.get("attempt")
                        for g in record["exceptions"]), "use one existing supervised repair")


def apply(db, record, operation, data, proof, event):
    require(operation == "update", "unknown source operation")
    if "finding" in data:
        issue = data["finding"]
        key = identifier(issue["id"])
        require(set(data) == {"finding"} and set(issue) == {"id", "impact", "affected", "owner", "needs"}
                and key not in record["queue"] and note(issue["impact"]) and note(issue["owner"])
                and strings(issue["affected"]) and set(issue["affected"]) <= record["tasks"].keys()
                and set(strings(issue["needs"])) <= record["queue"].keys(), "invalid or duplicate finding")
        record["queue"][key] = issue
        return
    if "resolve" in data:
        issue = record["queue"][data["resolve"]]
        require(record["candidate"] and not issue.get("resolution") and
                all(record["queue"][n].get("resolution") for n in issue["needs"]),
                "assemble and resolve prerequisites first")
        version, case = repair_case(db, record["project"], issue["id"])
        require(version == proof[0], "repair changed during resolution")
        if case:
            require(case["phase"] in ("verified", "bound") and case["policy"]["repo"] == record["repo"],
                    "verify the matching supervised repair before resolving")
            issue.update(verified_case=version, attempt=case["last_result"]["id"], proof=proof[3])
        issue.update(resolution=note(data["evidence"]), candidate=record["candidate"],
                     patch_paths=proof[1], inputs=proof[2])
        return
    if "prerequisite" in data:
        grant = data["prerequisite"]
        require(set(data) == {"prerequisite"} and set(grant) == {
            "dependency", "evidence", "authorization", "correction", "behavior", "check"
        } and all(note(v) == v for v in grant.values()), "document the prerequisite and authority")
        version, case = read(db, (record["project"], identifier(grant["behavior"])))
        common_blocker(record, grant, case)
        record["exceptions"].append(dict(grant, case=version))
        return
    name = data["id"]
    require(name in record["tasks"] and name not in record["exclusions"], "unknown or parked source")
    row = record["tasks"][name]
    require(data.get("attempt") == row.get("attempt"), "supply the current attempt")
    from . import scheduling
    for field in ("owner", "next"):
        if field in data:
            row[field] = note(data[field])
    before = states(record)
    require(before[name] != "unknown", "resolve unknown scope by approved revision")
    if data.get("state") == "written":
        require(before[name] in ("ready", "in_progress"), "finish dependencies or resume first")
        require(set(data) - {"attempt"} == {"id", "state", "change", "ref", "paths", "tests", "wiring", "shared"}
                and data["shared"] is True and all(data[k] == row[k] for k in ("paths", "tests", "wiring")),
                "attest all required paths, tests and wiring in the shared candidate")
        scheduling.finish_attempt(row, "written")
        movement(row, data)
        row.update(state="written", next=row["check"])
        record.update(last=name, streak=0)
        after = states(record)
        record["unlocked"] = sorted(k for k in before if before[k] == "blocked" and after[k] == "ready")
    elif row["state"] == "written":
        require(data.get("state") == "ready" and set(data) <= {"id", "state", "reason", "next"},
                "reopen missing source with a reason")
        row.update(state="ready", reason=note(data["reason"]), done=[])
        row["next"] = data.get("next", row["reason"])
        record.update(candidate=None, unlocked=[])
    else:
        scheduling.advance(record, row, data, before[name], event)


def movement(row, data):
    ref = data["ref"]
    require(isinstance(ref, dict) and set(ref) in ({"file", "symbol"}, {"diff"}, {"revision"})
            and all(note(v) for v in ref.values()), "supply file and symbol, diff or revision")
    if "file" in ref:
        relative(ref["file"])
    row.update(change=note(data["change"]), ref=ref, seconds=0)
    for key in ("blocker", "dependency", "decision", "retry", "proposal"):
        row.pop(key, None)


def states(record):
    rows = record["tasks"]
    result = {}
    for name, row in rows.items():
        state = row["state"]
        if name in record["exclusions"]:
            state = "parked"
        elif row["unknown"]:
            state = "unknown"
        elif state in ("ready", "in_progress") and any(
                rows[n]["state"] != "written" for n in row["needs"]):
            state = "blocked"
        result[name] = state
    return result


def snapshot(record):
    from .scheduling import choose, suppressed
    current = states(record)
    counts = {k: list(current.values()).count(k) for k in
              ("written", "ready", "in_progress", "blocked", "stalled", "parked", "unknown")}
    total = len(current) - counts["parked"]
    written = counts["written"]
    percent = (200 * written + total) // (2 * total) if total and not counts["unknown"] else None
    summary = f"{written}/{total} written"
    if percent is not None:
        summary += f" ({percent}%)"
    else:
        summary += " (unknown scope)" if counts["unknown"] else " (no active scope)"
    rows = {k: dict(r, state=current[k]) for k, r in record["tasks"].items()}
    blockers = {k: r.get("blocker") or [n for n in r["needs"] if current[n] != "written"]
                for k, r in rows.items() if current[k] in ("stalled", "blocked", "unknown")}
    queue = record["queue"]
    queued = [k for k in queue_order(queue) if not queue[k].get("resolution")]
    phase = "coding" if not record["candidate"] else "repairs" if queued else "verification"
    selected = choose(rows, record["streak"])
    skipped = sorted(k for k, r in rows.items() if current[k] in ("ready", "in_progress") and suppressed(r))
    missing = sorted(k for k, r in rows.items() if current[k] != "parked" and r.get("awaiting"))
    if selected:
        row = rows[selected]
        action = row.get("proposal", {}).get("action", row["next"])
    elif skipped:
        action = ", ".join(skipped) + ": change approach or provide new evidence"
    elif missing:
        action = ", ".join(missing) + ": outcome unknown, recover the pending result"
    elif total and written == total:
        action = {"coding": "record shared candidate", "repairs": "resolve queued prerequisites",
                  "verification": "check verification board"}[phase]
    else:
        action = "identify missing input or common blocker"
    return dict(project=record["project"], version=record["version"], revision=record["revision"],
                validations={k: {"status": v["status"], "names": v["names"], "candidate": v["candidate"]}
                             for k, v in record.get("validations", {}).items()},
                repo=record["repo"], changes=record["changes"], candidate=record["candidate"],
                tasks=rows, counts=counts, written=written, total=total, percent=percent, summary=summary,
                last=record["last"], unlocked=record["unlocked"], blockers=blockers,
                queue=record["queue"], queued=queued, exceptions=record["exceptions"],
                phase=phase, verification="deferred" if phase != "verification" else "pending",
                next=selected, action=action, suppressed=skipped, receipt=record.get("receipt"))


def roots(record):
    return sorted({path for name, row in record["tasks"].items() if name not in record["exclusions"]
                   for path in row["paths"] + row["tests"] + row.get("config", [])})


def capture(record):
    return sources(Path(record["repo"]), roots(record), {}, time.monotonic() + 30)


def inventory(record):
    return digest(encode(capture(record)))


def under(name, paths):
    return any(p == "." or name == p or name.startswith(p + "/") for p in paths)


def identity(case, runtime):
    rules, result = case["policy"], case["last_result"]
    return digest(encode([rules["repo"], rules["base"], rules["checks"], runtime,
                          result["id"], result["patch"], result["tree"]]))


def contract(record, issue, patch_paths):
    contracts = {}
    paths = set(patch_paths)
    pending = list(issue["affected"])
    while pending:
        name = pending.pop()
        if name in contracts:
            continue
        row = record["tasks"][name]
        contracts[name] = {k: row.get(k, []) for k in ("paths", "tests", "config", "needs", "wiring", "check")}
        pending.extend(row["needs"])
        paths.update(row["paths"] + row["tests"] + row.get("config", []))
    return contracts, paths


def issue_inputs(record, issue, files, patch_paths):
    contracts, paths = contract(record, issue, patch_paths)
    relevant = {k: v for k, v in files.items() if under(k, paths)}
    upstream = [(name, record["queue"][name].get("inputs"), record["queue"][name].get("proof"))
                for name in issue["needs"]]
    return digest(encode([record["repo"], contracts, relevant, upstream]))


def git_files(files, paths):
    # Git preserves the executable bit, not the runner's umask.
    return {k: (v and [v[0] & 0o100, v[1]]) for k, v in files.items() if under(k, paths)}


def compose(root, record, cases, snapshot):
    """Prove individual trees first, then replay together in the private index."""
    from . import runner
    patches, paths = {}, set()
    for name, case in cases.items():
        rules = case["policy"]
        require(rules["repo"] == record["repo"] and rules["base"] == snapshot.base,
                "use matching repositories and a common verified base")
        patches[name] = runner.verified(root, case)
        snapshot.git("read-tree", snapshot.base)
        snapshot.git("apply", "--cached", "--binary", "--whitespace=nowarn", "-", data=patches[name])
        tree = snapshot.git("write-tree").decode().strip()
        require(tree == case["last_result"]["tree"], "patch did not reproduce candidate")
        raw = snapshot.git("diff", "--name-only", "--no-renames", "-z", snapshot.base, tree, "--")
        require(raw, "empty verified repair")
        paths.update(os.fsdecode(p) for p in raw.split(b"\0") if p)
    require(all(under(p, roots(record)) for p in paths), "include verified paths in source scope")
    if len(cases) > 1:
        snapshot.git("read-tree", snapshot.base)
        for patch in patches.values():
            snapshot.git("apply", "--cached", "--3way", "--binary", "--whitespace=nowarn", "-", data=patch)
    snapshot.cwd = snapshot.cwd.parent / "combined"
    snapshot.cwd.mkdir()
    snapshot.env["GIT_WORK_TREE"] = str(snapshot.cwd)
    snapshot.validate()
    snapshot.git("checkout-index", "--all", "--index")
    combined = sources(snapshot.cwd, ["."], {}, snapshot.deadline)
    require(git_files(combined, paths) == git_files(record["files"], paths),
            "apply all verified changes and reassemble before resolving")
    return sorted(paths), combined


def verified_paths(root, record, case, issue):
    """A note can only reuse the actual standalone inputs, never approve changed ones."""
    from . import runner
    from .git import Snapshot
    rules = case["policy"]
    runtime = runner.runtime()
    require(case["phase"] in {"verified", "bound"}, "verify the supervised repair first")
    require(case["last_result"].get("runtime") == runtime, "verify this runtime explicitly")
    deadline = time.monotonic() + min(30, rules["seconds"])
    with runner.workspace(root) as (scratch, storage):
        snapshot = Snapshot(rules, scratch, storage, deadline)
        paths, standalone = compose(root, record, {issue["id"]: case}, snapshot)
        # Git replay proves patch inclusion. Reuse also needs every declared
        # permission bit as observed by the original supervised checks.
        relevant = issue_inputs(record, issue, record["files"], paths)
        permissions = digest(encode({k: v[0] for k, v in standalone.items() if v is not None}))
        require(permissions == case["last_result"].get("permissions") and not issue["needs"]
                and issue_inputs(record, issue, standalone, paths) == relevant,
                "verify changed or uncertain inputs with source verify")
        proof = identity(case, runtime)
        require(not any(h.get("proof") == proof and h.get("inputs") != relevant
                        for h in issue.get("history", [])), "changed inputs require source verify")
        require(not any(v["manifest"] == record["manifest"] and issue["id"] in v["names"]
                        and v["attempts"][issue["id"]] == case["last_result"]["id"]
                        for v in record.get("validations", {}).values()), "use supervised candidate proof")
        require(inventory(record) == record["manifest"], "source changed while resolving")
        return paths, proof


def guard_jobs(db, root, project, record, repo):
    from . import speed
    for (name,) in db.execute("SELECT behavior FROM cases WHERE project=?", (project,)):
        _, case = read(db, (project, name))
        require(case["phase"] != "running" and not case.get("validation"), "supervised repair still running")
        if record is None:
            require(case["policy"]["repo"] == str(repo), "existing repair belongs to a different repository")
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='speed'").fetchone() and db.execute(
            "SELECT 1 FROM speed WHERE project=?", (project,)).fetchone():
        pinned = speed.load(db, project)
        require(not any(speed.active(root, runs) for runs in pinned["runs"].values()), "tasks still running")
        if record is None:
            require(not pinned.get("tracked"), "recover authoritative source record")
            require(pinned["spec"]["mode"] == "new" and pinned["spec"]["repo"] == str(repo),
                    "enroll only a matching new project")
            pinned["tracked"] = True
            speed.save(db, pinned)


def reserve_repair(db, case, args, attempt, evidence):
    checked_source, versions = evidence
    record = load(db, case["project"])
    require(linked_versions(db, case["project"], versions) and
            (record and record["version"]) == (checked_source and checked_source["version"]),
            "source or proof changed during reservation")
    if record and record["candidate"]:
        refresh_queue(db, record, snapshot(checked_source)["queued"])
    if not record:
        return
    require(record["repo"] == case["policy"]["repo"], "wrong source repository")
    if record["candidate"]:
        require(not any(v["status"] == "running" for v in record.get("validations", {}).values()),
                "candidate verification pending")
        if snapshot(record)["phase"] == "repairs":
            issue = record["queue"].get(case["behavior"])
            require(issue and not issue.get("resolution") and
                    all(record["queue"][n].get("resolution") for n in issue["needs"]),
                    "resolve prerequisite findings first")
        return
    grants = record["exceptions"]
    require(grants and args.action in ("run", "codex") and args.by == case["policy"]["owner"],
            "defer supervised checks during coding")
    grant = grants[-1]
    common_blocker(record, grant, case)
    require(grant.get("version") == record["version"] and not grant.get("expired") and "attempt" not in grant and grant["case"] == args.expect
            and grant["behavior"] == case["behavior"] and grant["correction"] == note(args.why),
            "no matching prerequisite authorization")
    grant["attempt"] = attempt
    save(db, record)
