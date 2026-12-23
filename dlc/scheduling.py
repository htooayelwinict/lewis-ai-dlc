"""Action-boundary decisions. The runner never infers active time from a wall clock."""

from .ledger import require
from .policy import note


def charge(row, data):
    if "intervals" in data:
        require("seconds" not in data and isinstance(data["intervals"], list), "use one clock source")
        old = row["intervals"]
        merged = []
        for start, end in sorted(old + data["intervals"]):
            require(type(start) is type(end) is int and 0 <= start < end, "invalid active interval")
            if merged and start <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], end)
            else:
                merged.append([start, end])
        # Retain coverage even across a reset so late delivery cannot bill it again.
        seconds = sum(b-a for a, b in merged) - sum(b-a for a, b in old)
        row["intervals"] = merged
    elif "seconds" in data:
        seconds = data["seconds"]
        require(type(seconds) is int and seconds >= 0, "invalid active seconds")
    else:
        return
    row["seconds"] = (row["seconds"] or 0) + seconds


def clear_blocker(row):
    row.pop("blocker", None)
    row.pop("dependency", None)


def finish_attempt(row, outcome):
    attempt = row.pop("attempt", None)
    if attempt:
        entry = row["attempts"][attempt]
        entry.update(outcome=outcome, seconds=row["seconds"])
        for key in ("blocker", "dependency"):
            if key in row:
                entry[key] = row[key]
    for key in ("retry", "proposal", "awaiting"):
        row.pop(key, None)


def advance(record, row, data, state, event):
    common = {"id", "next", "owner", "attempt"}
    require(data.keys() <= common | {"seconds", "intervals", "state", "blocker", "dependency",
                                     "milestone", "change", "ref", "resume", "failed", "propose", "outcome"},
            "unknown action field")
    require(len(data.keys() & {"milestone", "failed", "propose", "resume", "outcome"}) <= 1,
            "one action at a time")
    if state == "stalled":
        if "resume" not in data:
            require(data.keys() <= common, "supply a new reason and one bounded action to resume")
            return
        reason = data["resume"]
        require(data.keys() <= common | {"resume"} and "next" in data and len(reason) == 1
                and set(reason) <= {"evidence", "dependency", "approach"}, "invalid resume")
        reason = {k: note(v) for k, v in reason.items()}
        require(reason not in row["resumes"], "resume requires a new basis")
        row["resumes"].append(reason)
        clear_blocker(row)
        row.setdefault("attempts", {})[event] = dict(reason=reason, edit=row["next"])
        row.update(state="in_progress", attempt=event, decision="bounded_edit")
        return

    pending = row.get("attempt")
    require("resume" not in data and data.get("state", "ready") in ("ready", "in_progress", "blocked"),
            "invalid state transition")
    if "outcome" in data:
        require(pending and data["outcome"] == "no_movement", "expected a pending no_movement outcome")
    failure = "failed" in data or "outcome" in data
    if pending and not failure:
        require(not data.keys() & {"blocker", "dependency", "state"}, "report the outcome first")
    if "state" in data or data.keys() & {"blocker", "dependency"} or failure:
        clear_blocker(row)
        if "state" in data:
            row["state"] = data["state"]
        if "blocker" in data:
            row["blocker"] = note(data["blocker"])
            if "dependency" in data and data.get("state", "blocked") == "blocked":
                row["dependency"] = note(data["dependency"])
    charge(row, data)
    if "milestone" in data:
        from .progress import movement
        part = note(data["milestone"])
        require(state in ("ready", "in_progress") and part in row["milestones"]
                and part not in row["done"], "new required part only")
        require(data["ref"] != row.get("ref") or note(data["change"]) != row.get("change"),
                "describe the distinct change to this symbol")
        finish_attempt(row, "milestone")
        movement(row, data)
        row["done"].append(part)
        row.update(state="in_progress")
        record["streak"] += 1
        return
    require(not data.keys() & {"change", "ref"}, "only record source movement with a required part")
    if "failed" in data or "propose" in data:
        action = data.get("failed", data.get("propose"))
        required = {"action", "inputs", "evidence"}
        require(required <= action.keys() <= required | {"approach"}, "identify the action and evidence")
        action = {k: note(v) for k, v in action.items()}
        repeat = any(all(action.get(k) == old.get(k) for k in ("inputs", "evidence", "approach"))
                     for old in row["failures"])
        if failure:
            require(row.get("proposal", action) == action, "report the reserved edit")
            if not repeat:
                row["failures"].append(action)
            row["decision"] = "change_approach"
        else:
            require(not row.get("awaiting") and "proposal" not in row, "report the reserved edit first")
            row["decision"] = "skip_repeat" if repeat else "attempt"
            if not repeat:
                row["proposal"] = action
                if pending:
                    row["attempts"][pending]["proposal"] = action
    if pending:
        if not failure:
            return
        if "outcome" in data and "proposal" in row:
            row["failures"].append(row["proposal"])
        finish_attempt(row, data.get("outcome", "failed"))
    elif failure:
        row.pop("proposal", None)
    seconds = row["seconds"] or 0
    if seconds >= 1800:
        row.pop("proposal", None)
        row.update(state="stalled", decision="switch", blocker=row.get("blocker", "missing blocker evidence"))
    elif (seconds >= 900 and "proposal" not in row and not data.keys() & {"failed", "propose"}
          and row.get("decision") not in ("skip_repeat", "change_approach")):
        row["decision"] = "take_prerequisite" if row["state"] == "blocked" else "direct_edit"


def suppressed(row):
    return row.get("decision") in ("skip_repeat", "change_approach")


def choose(rows, streak):
    eligible = [r for r in rows.values() if r["state"] in ("ready", "in_progress")
                and not suppressed(r) and not r.get("awaiting")]
    if not eligible:
        return None

    def rank(row):
        unlocks = sum(row["id"] in other["needs"] and other["state"] == "blocked"
                      for other in rows.values())
        closing = ()
        if streak >= 2:
            closing = (row["state"] != "in_progress", len(row["milestones"]) - len(row["done"]))
        return (*closing, -row["priority"], -unlocks,
                row["state"] != "in_progress", row["id"])

    return min(eligible, key=rank)["id"]
