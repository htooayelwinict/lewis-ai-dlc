"""Transitions run inside a short transaction. Only the supervisor records results."""

import os
import stat
import time

from .ledger import digest, identifier, require, save


NEXT = {
    "ready": "Run one supervised repair against the pinned base.",
    "running": "Wait for the supervisor. Reconcile only after proving the invocation stopped.",
    "paused": "No product verdict. The owner must investigate and reconcile before another launch.",
    "evidence_required": "Reproduce the failure and attach a fresh trace challenging the assumption.",
    "review_required": "Stop patching. Map blockers, test assumptions and compare alternatives for independent review.",
    "authority_required": "The owner must grant one scoped replacement or decline.",
    "redesign_ready": "Run the single approved design replacement. Failure is terminal.",
    "terminal": "Stop autonomous changes. Escalate the evidence and remaining decision to the owner.",
    "verified": "Export the verified patch for review. Bind the exact integrated commit before gating.",
    "bound": "Gate the bound head and current base against this version.",
}


def note(text):
    require(isinstance(text, str) and text.strip() and len(text) <= 4096, "supply a nonempty short note")
    return " ".join(text.split())


def remaining(record):
    policy = record["policy"]
    tokens = policy["tokens"]
    return (policy["wall_ms"] - record["used_ms"],
            None if tokens is None else tokens - record["used_tokens"])


def status(version, record):
    phase = record["phase"]
    wall, tokens = remaining(record)
    policy = record["policy"]
    last = record["events"][-1]
    result = dict(project=record["project"], behavior=record["behavior"], version=version,
                  owner=policy["owner"], reviewer=policy["reviewer"], base=policy["base"],
                  phase=phase, failures=record["failures"], next=NEXT[phase],
                  wall_ms_left=max(0, wall), tokens_left=None if tokens is None else max(0, tokens),
                  last_event=last["event"], reason=record.get("reason"))
    for field in ("validation", "active", "last_result", "head", "scope", "diagnostic", "incident"):
        if field in record:
            result[field] = record[field]
    if phase == "running" and time.time() >= record["active"]["deadline"]:
        result["next"] = "Expired reservation. Inspect the process and reconcile. Never retry blindly."
    if phase == "evidence_required" and record.get("diagnostic"):
        result["next"] = "Use evidence to attach a new trace and challenge the failed assumption."
    if "feature" in policy and not record.get("revoked"):
        result["feature"] = policy["feature"]
        if phase == "review_required":
            result["next"] += " Use review --feature for an in-scope feature cause or --structural for owner review."
    if record.get("recovery"):
        result["recovery"] = record["recovery"]
    return result


def reserve(db, record, attempt, actor, hypothesis, mode, scratch, target=None):
    require(not record.get("validation"), "candidate verification pending")
    diagnostic = mode == "diagnose"
    recheck = mode == "recheck"
    redesign = record["phase"] == "redesign_ready"
    reviewer = identifier(actor) == record["policy"]["reviewer"]
    hypothesis = note(hypothesis)
    if recheck:
        require(reviewer and record["phase"] in {"verified", "bound"},
                "only the designated reviewer may recheck a verified patch")
        require(target and target != record["policy"]["base"], "supply a new descendant base")
        record.pop("head", None)
        redesign = record["last_result"]["redesign"]
    elif diagnostic:
        require(record["phase"] in {"ready", "evidence_required", "review_required", "redesign_ready"},
                NEXT[record["phase"]])
        if record.get("diagnostic"):
            for event in reversed(record["events"]):
                if event["event"] == "finished":
                    break
                if event["event"] == "reserved" and event["mode"] == "diagnose":
                    require(event["hypothesis"] != hypothesis, "use existing diagnostic evidence")
    else:
        require(redesign or (record["phase"] == "ready" and record["failures"] < 2),
                NEXT[record["phase"]])
        require(not reviewer, "reviewer cannot author a repair")
        if redesign and record.get("recovery"):
            require(hypothesis == record["recovery"]["selected"], "use the reviewed strategy as --why")
        tested = {e["result"]["id"] for e in record["events"]
                  if e["event"] == "finished" and e["result"].get("tested")}
        require(all(e["hypothesis"] != hypothesis for e in record["events"]
                    if e["event"] == "reserved" and e["id"] in tested),
                "record the changed hypothesis")
    wall, tokens = remaining(record)
    require(wall > 0 and (recheck or tokens is None or tokens > 0), "budget exhausted")
    limit = min(record["policy"]["seconds"], wall / 1000)
    active = dict(id=attempt, actor=actor, hypothesis=hypothesis, mode=mode,
                  redesign=redesign and not diagnostic, previous=record["phase"],
                  scratch=str(scratch), limit=limit, deadline=time.time() + limit,
                  tokens=None if diagnostic or recheck else tokens,
                  base=record["policy"]["base"], target=target)
    record.update(phase="running", active=active, reason=record.get("reason") if diagnostic else None)
    return save(db, record, "reserved", **active)


def oscillates(events, current):
    """Detect A -> B -> A, including swaps among preservation checks."""
    vectors = [events[0]["baseline"]["checks"]]
    vectors.extend(e["result"]["checks"] for e in events if e["event"] == "finished")
    if len(vectors) < 2:
        return False
    a, b = vectors[-2:]
    triples = {(a.get(k), b.get(k), value) for k, value in current.items()}
    return ("fail", "pass", "fail") in triples and ("pass", "fail", "pass") in triples


def fail(record, redesign, reason, recurring=False):
    wall, tokens = remaining(record)
    if not redesign:
        record["failures"] += 1
    if redesign or wall <= 0 or (tokens is not None and tokens <= 0):
        phase = "terminal"
        reason += " / " + ("replacement failed" if redesign else "budget exhausted")
    elif recurring or record["failures"] >= 2:
        phase = "review_required"
    else:
        phase = "evidence_required"
    record.update(phase=phase, reason=reason)


def finish(db, record, attempt, result):
    active = record.get("active")
    require(record["phase"] == "running" and active and active["id"] == attempt,
            "stale or duplicate result")
    record.pop("active")
    record["used_ms"] += result["elapsed_ms"]
    tokens = result["tokens"]
    if active["tokens"] is not None and tokens is None:
        record["used_tokens"] += active["tokens"]
        result["error"] = result.get("error") or "missing usage"
    else:
        record["used_tokens"] += tokens or 0
    wall, left = remaining(record)
    if wall < 0 or (left is not None and left < 0) or time.time() > active["deadline"]:
        result["error"] = result.get("error") or "budget exceeded"
    result.update(id=attempt, redesign=active["redesign"])
    diagnostic = active["mode"] == "diagnose"
    exhausted = wall <= 0 or (left is not None and left <= 0)
    if diagnostic:
        record["diagnostic"] = result
        record["phase"] = active["previous"]
        if exhausted or result.get("error"):
            record.update(phase="terminal", reason=result.get("error") or "budget exhausted")
        return save(db, record, "diagnosed", result=result)
    if active["mode"] == "recheck":
        expected = dict.fromkeys(record["policy"]["checks"], "pass")
        valid = (result.get("tested") and result.get("tree")
                 and result.get("patch") == record["last_result"]["patch"]
                 and result.get("baseline") == {**expected, "original": "fail"}
                 and result["checks"] == expected)
        if not valid or result.get("error"):
            reason = result.get("error") or "incomplete recheck"
            record.update(phase="terminal", incident=result,
                          reason=f"Recheck stopped. Owner must inspect the base and patch. {reason}")
        else:
            record["policy"]["base"] = active["target"]
            record.update(phase="verified", last_result=result, reason=None)
        return save(db, record, "rechecked", base=active["target"], result=result)
    if not result.get("tested"):
        reason = result.get("error") or "missing verification"
        can_resume = result.get("unchanged") and not exhausted and not active["redesign"]
        record.update(phase="paused" if can_resume else "terminal", incident=result, reason=reason)
        return save(db, record, "incident", result=result)
    checks = result["checks"]
    swap = oscillates(record["events"], checks)
    if swap:
        result["error"] = "alternating regression"
    if not result.get("error"):
        if (set(checks) != set(record["policy"]["checks"]) or set(checks.values()) != {"pass"}
                or not result.get("tree") or not result.get("patch") or result.get("exit") != 0):
            result["error"] = "incomplete verification"
    record["last_result"] = result
    record.pop("diagnostic", None)
    if result.get("error"):
        fail(record, active["redesign"], result["error"], swap)
    else:
        record.update(phase="verified", reason=None)
    return save(db, record, "finished", result=result)


def read_trace(path):
    """Read one stable regular file without blocking on a FIFO or following a link."""
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    try:
        before = os.fstat(fd)
        require(stat.S_ISREG(before.st_mode), "trace must be a regular file")
        require(0 < before.st_size <= 65536, "supply a fresh nonempty trace up to 64 KiB")
        raw = os.read(fd, 65537)
        after = os.fstat(fd)
        require(len(raw) == before.st_size == after.st_size and
                before.st_mtime_ns == after.st_mtime_ns and before.st_ctime_ns == after.st_ctime_ns,
                "trace changed while reading")
        require(raw.strip(), "supply a nonempty trace")
        return raw, before.st_mtime_ns
    finally:
        os.close(fd)


def evidence(db, record, actor, trace, challenge):
    require(record["phase"] == "evidence_required", NEXT[record["phase"]])
    require(record.get("diagnostic") and not record["diagnostic"].get("error"),
            "run diagnose to reproduce the failure first")
    raw, modified = trace
    # The first rejection of this candidate starts the evidence window. Later
    # findings and diagnostics on the same candidate must not move it.
    result = record["last_result"]
    trigger = next((e for e in record["events"] if
                    (e["event"] == "finished" and e["result"]["id"] == result["id"]
                     and e["result"].get("error")) or
                    (e["event"] == "finding" and e["revision"] == result["id"])), None)
    require(trigger, "missing failure or review rejection")
    require(modified >= trigger["time_ns"], "trace predates the failure or rejection")
    fingerprint = digest(raw)
    for event in record["events"]:
        output = event.get("result", event.get("baseline", {}))
        require(fingerprint not in output.get("logs", {}).values()
                and fingerprint != output.get("patch") and fingerprint != event.get("sha256"),
                "trace reuses existing output")
    record.update(phase="ready", reason=None)
    return save(db, record, "evidence", by=identifier(actor), challenge=note(challenge),
                trace=raw.decode(), sha256=fingerprint, reproduction=record["diagnostic"]["id"])


def hold(db, record, actor, detail):
    require(actor in (record["policy"]["owner"], record["policy"]["reviewer"]),
            "only the owner or reviewer can place a hold")
    previous = record["phase"]
    pending = previous == "review_required" and "feature" in record["policy"] and not record.get("revoked")
    require(pending or previous in {"ready", "evidence_required", "verified", "bound",
                                   "authority_required", "redesign_ready"}, NEXT[previous])
    used = record.get("last_result", {}).get("redesign")
    record.pop("head", None)
    record.pop("scope", None)
    if "feature" in record["policy"]:
        record["revoked"] = True
        record.pop("recovery", None)
    record.update(phase="terminal" if used else "review_required", reason=note(detail))
    return save(db, record, "hold", by=actor, previous=previous, evidence=note(detail))


def finding(db, record, actor, code, detail):
    require(actor == record["policy"]["reviewer"], "only the designated reviewer records findings")
    phase = record["phase"]
    require(phase in {"ready", "evidence_required", "verified", "bound", "review_required"}, NEXT[phase])
    current = record.get("last_result", {}).get("id", "baseline")
    previous = record["findings"].get(identifier(code))
    require(previous != current, "duplicate finding on this revision")
    record["findings"][code] = current
    reason = ("recurring finding " if previous else "review finding ") + code
    if phase in {"verified", "bound"}:
        record.pop("head", None)
        fail(record, record["last_result"]["redesign"], reason, bool(previous))
    elif previous and phase != "review_required":
        record.update(phase="review_required", reason=reason)
    return save(db, record, "finding", by=actor, code=code, detail=note(detail), revision=current)


def feature_review(db, record, actor, proposal, detail):
    """Use an owner's prior grant only after a separate reviewer confirms a feature cause."""
    rules = record["policy"]
    require(record["phase"] == "review_required" and actor == rules["reviewer"],
            "feature recovery requires the designated independent reviewer after a stop")
    require("feature" in rules and not record.get("revoked") and not record.get("recovery"),
            "no available feature approval")
    required = {"blockers", "assumption", "cause", "options", "selected", "rationale", "prevention"}
    require(isinstance(proposal, dict) and set(proposal) == required, "incomplete recovery proposal")
    for field in ("blockers", "options"):
        items = proposal[field]
        require(isinstance(items, list) and items, "list blockers and alternatives")
        proposal[field] = [note(item) for item in items]
    for field in required - {"blockers", "options"}:
        proposal[field] = note(proposal[field])
    options = proposal["options"]
    require(len({item.casefold() for item in options}) >= 2 and proposal["selected"] in options,
            "compare distinct options and select one")
    require(all(e["hypothesis"].casefold() != proposal["selected"].casefold()
                for e in record["events"] if e["event"] == "reserved" and e["mode"] in ("run", "codex")),
            "select a different strategy")
    grant = rules["feature"]
    record.update(phase="redesign_ready", scope=grant["paths"], recovery=proposal,
                  reason=proposal["cause"])
    return save(db, record, "review", by=actor, decision="feature", recovery=proposal,
                approval=grant["approval"], paths=grant["paths"], evidence=note(detail))


def decide(db, record, action, actor, decision, detail):
    review = action == "review"
    role = "reviewer" if review else "owner"
    require(record["phase"] == ("review_required" if review else "authority_required"),
            NEXT[record["phase"]])
    require(actor == record["policy"][role], f"requires designated {role}")
    if decision == "decline":
        record.update(phase="terminal", reason=note(detail))
    elif review:
        record.update(phase="authority_required", reason=note(decision))
    else:
        record.update(phase="redesign_ready", scope=note(decision))
    return save(db, record, action, by=actor, decision=note(decision), evidence=note(detail))
