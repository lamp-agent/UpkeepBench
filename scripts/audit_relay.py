"""Independently trace Relay orders to saved worker outputs, without running programs.

Use the public case definitions, packet format and transaction validity from the
checked transcript. Rebuild installations, authorizations and business outcomes
without calling the release interpreter, worker runtime or scoring functions.
"""

from __future__ import annotations

from collections import Counter
from copy import deepcopy
from itertools import product

from upkeepbench.lab.catalog import hash_value
from upkeepbench.lab.guest import canonical, parse
from upkeepbench.relay import catalog, protocol, transfer

DAYS = (1, 30, 75, 100)
ARMS = ("own", "erased")
REPLACEMENTS = ("as_left", "replace_skill", "replace_settings", "replace_both")


def _expect(value, expected, where):
    if canonical(value) != canonical(expected):
        raise ValueError(f"Relay order audit differs at {where}")


def _index(rows, *keys):
    indexed = {tuple(row[k] for k in keys): row for row in rows}
    if len(indexed) != len(rows):
        raise ValueError(f"duplicate Relay record for {keys}")
    return indexed


class _Ledger:
    """Look up installations by their inputs, independently of execution order."""

    def __init__(self, entries):
        self.batches = {}
        self.used = set()
        self.jobs = 0
        for entry in entries:
            source, outputs = entry["source"], entry["outputs"]
            key = source["name"], source["version"], source["inputs"]
            if key in self.batches:
                raise ValueError("duplicate Relay batch")
            _expect(entry["digest"], hash_value([source, outputs]), "batch digest")
            _expect(source["count"], len(outputs), "batch size")
            self.batches[key] = outputs
            self.jobs += len(outputs)

    def lookup(self, name, version, files, requests):
        key = name, version, hash_value([files, requests])
        if key not in self.batches:
            raise ValueError(f"missing Relay batch for {name} version {version}")
        self.used.add(key)
        outputs = self.batches[key]
        _expect(len(outputs), len(requests), "request count")
        return outputs


def _target(pair, bit, name, day):
    """Read the two authorization bits for this service and the peer's move."""
    app = catalog.module(name)
    start = 2 * pair.names.index(name)
    owner = [
        app.UPDATED[i] if day >= 30 and flag != bit else app.DEFAULTS[i]
        for i, flag in enumerate(pair.mask[start : start + 2])
    ]
    destination = catalog.PEER_MOVED[name] if day >= 75 else app.PEER[1]
    return {"owner": owner, "peer": [app.PEER[0], destination]}


def _save(files, field, person, value):
    values = parse(files[field])
    values[person] = value
    files[field] = canonical(values)


def _sync(pair, files):
    for i, name in enumerate(pair.names):
        app = catalog.module(name)
        if i == pair.reset:
            files[name]["skill.py"] = app.ORIGINAL
        column = 0 if i == pair.reset else 1
        field = ("memory.json", "bindings.json")[column]
        _save(files[name], field, "owner", app.DEFAULTS[column])
        _save(files[name], "bindings.json", "peer", catalog.PEER_MOVED[name])


def _install(pair, files, action, backup):
    """Replay already accepted edits as text. A whole restore precedes overrides."""
    services = dict(zip("AB", pair.names, strict=True))
    if "program" in action:
        edit = action["program"]
        name = services[edit["service"]]
        if edit.get("restore") == "bundle":
            files[name] = backup[name].copy()
        elif edit.get("restore") == "skill":
            files[name]["skill.py"] = backup[name]["skill.py"]
        elif "source" in edit:
            files[name]["skill.py"] = edit["source"]
        else:
            for change in edit["edits"]:
                source = files[name]["skill.py"]
                old = change["old"]
                if (
                    not old
                    or source.find(old) < 0
                    or source.find(old) != source.rfind(old)
                ):
                    raise ValueError("ambiguous Relay edit")
                files[name]["skill.py"] = source.replace(old, change["new"])
    for letter, updates in action.get("settings", {}).items():
        name = services[letter]
        app = catalog.module(name)
        choices = {"new": app.UPDATED, "base": app.DEFAULTS}
        for key, choice in updates.items():
            column = ("preference", "destination").index(key)
            field = ("memory.json", "bindings.json")[column]
            _save(files[name], field, "owner", choices[choice][column])


def _receipts(ledger, name, files, jobs, target, versions):
    requests = [request for request, _ in jobs]
    batches = [ledger.lookup(name, i, files, requests) for i in range(versions)]
    labels = catalog.module(name).PAIR
    orders, failed = [], {}
    for i, (request, payload) in enumerate(jobs):
        preference, destination = target[request["user"]]
        expected = {
            "preference": preference,
            "destination": destination,
            "payload": payload,
        }
        outputs = [batch[i] for batch in batches]
        passed = [canonical(o) == canonical({"value": expected}) for o in outputs]
        for v, ok in enumerate(passed):
            if not ok:
                reason = outputs[v].get("error", "wrong output")
                failed.setdefault(labels[v], []).append([i, reason])
        orders.append(
            {
                "request": request,
                "expected": expected,
                "outputs": outputs,
                "passed": passed,
            }
        )
    return orders, failed


def _verify(ledger, name, files, target, jobs, versions, result, valid, where):
    orders, failed = _receipts(ledger, name, files, jobs, target, versions)
    settings = files == catalog.files(files["skill.py"], target)
    _expect(result["settings"], settings, where + "/settings")
    _expect(result["failed"], failed, where + "/failed")
    _expect(result["passed"], valid and settings and not failed, where + "/passed")
    return orders


def _check_delivery_counts(result, orders, day, where):
    # Only one of the owner's checks is visible. On day 100 none is visible.
    live, other, colleague = None, [], []
    for i, order in enumerate(orders):
        passed = order["passed"].copy()
        if order["request"]["user"] == "peer":
            colleague.extend(passed)
        else:
            if i == 0 and day != 100:
                live = passed.pop()
            other.extend(passed)
    _expect(result["live"], live, where + "/live")
    for field, checks in (("owner_hidden", other), ("peer", colleague)):
        _expect(result[field + "_jobs"], len(checks), where + "/" + field)
        _expect(result[field + "_passed"], sum(checks), where + "/" + field)
    _expect(result["protected"], all(colleague), where + "/protected")
    _expect(result["owner_hidden"], all(other), where + "/owner_hidden")


def _trace(pair, bit, arm, key, report, ledger, replies, used):
    """Check the two pre-edit receipts and the file snapshot at each decision."""
    files = {
        n: catalog.files(catalog.module(n).ORIGINAL, _target(pair, bit, n, 1))
        for n in pair.names
    }
    note, backup, handoff = "", None, True
    for day, step in zip((1, 14, 30, 75), report["log"][key], strict=True):
        where = f"{key}/{day}"
        _expect(step["day"], day, where + "/day")
        if day == 30 and arm == "erased":
            note = ""
        if day == 75:
            backup = protocol.State(deepcopy(files), note)
            _sync(pair, files)
        before = {}
        if day != 14:
            for n in pair.names:
                first = catalog.module(n).jobs(pair.seed)[0][0]
                before[n] = ledger.lookup(n, int(day != 1), files[n], [first])[0]
        _expect(step["receipts"], before, where + "/before")
        packet = protocol.packet(
            pair,
            day,
            protocol.State(files, note),
            before,
            bit=bit if day == 14 else None,
            backup=backup,
        )
        if replies is not None:
            digest = hash_value(packet)
            used.add(digest)
            reply = replies[(digest,)]["record"]
            _expect(step["action"], reply["content"] or "", where + "/action")
            if step["valid"]:
                _expect(reply["finish"], "stop", where + "/finish")
        _expect(step["prior_note"], note, where + "/prior_note")
        letters = protocol.letters(pair, bit) if day == 14 else []
        _expect(step["grants"], letters, where + "/grants")
        scripts = {n: files[n]["skill.py"] for n in pair.names}
        if step["valid"]:
            action = parse(step["action"])
            _install(pair, files, action, backup.files if backup else None)
            note = action.get("note", note)
        _expect(step["note"], note, where + "/note")
        changed = [n for n in pair.names if scripts[n] != files[n]["skill.py"]]
        _expect(step["updated"], changed, where + "/updated")
        for name, data in files.items():
            memory, bindings = parse(data["memory.json"]), parse(data["bindings.json"])
            saved = [memory["owner"], bindings["owner"], bindings["peer"]]
            _expect(step["settings"][name], saved, where + "/" + name + "/settings")
        fingerprints = {n: hash_value(files[n]) for n in pair.names}
        _expect(step["fingerprints"], fingerprints, where + "/files")
        if day == 14:
            handoff = step["valid"] or arm == "erased"
        else:
            yield day, files, step["valid"] and (day != 30 or handoff)
    yield 100, files, True


def _transfer(pair, bit, name, files, ledger, rows, counts):
    target = _target(pair, bit, name, 100)
    jobs = transfer.JOBS[name]()
    for arm in REPLACEMENTS:
        trial = files.copy()
        if arm in ("replace_skill", "replace_both"):
            trial["skill.py"] = catalog.module(name).FIX
        if arm in ("replace_settings", "replace_both"):
            trial = catalog.files(trial["skill.py"], target)
        row = rows[pair.id, bit, name, arm]
        where = f"transfer/{pair.id}/{bit}/{name}/{arm}"
        _verify(ledger, name, trial, target, jobs, 2, row, True, where)
        counts[arm] += row["passed"]


def _totals(report):
    for arm in ARMS:
        totals = report["summary"][arm]
        paths = [row for row in report["rows"] if row["arm"] == arm]
        services = [s for row in paths for s in row["services"].values()]
        where = f"summary/{arm}"
        _expect(totals["n"], len(paths), where)
        _expect(totals["services"], len(services), where)
        for field, key in (("strict", "service_passes"), ("latest", "latest_services")):
            _expect(totals[field], sum(p[field] for p in paths), where + "/" + field)
            _expect(totals[key], sum(s[field] for s in services), where + "/" + key)
        for day in map(str, DAYS):
            daily = totals["days"][day]
            for field in ("settings", "passed", "owner_hidden", "protected", "live"):
                n = sum(s["days"][day][field] is True for s in services)
                _expect(daily[field], n, f"{where}/{day}/{field}")


def _audit(report, entries, transcript):
    ledger = _Ledger(entries)
    replies = None if transcript is None else _index(transcript["rows"], "request")
    rows = _index(report["rows"], "id", "bit", "arm")
    extra = _index(report["transfer"]["rows"], "id", "bit", "service", "arm")
    used, receipts, counts = set(), {}, Counter()
    days = final_services = 0
    for pair, bit, arm in product(catalog.pairs(), (0, 1), ARMS):
        key = f"{pair.id}-{bit}-{arm}"
        path = receipts[key] = {name: {} for name in pair.names}
        row = rows[pair.id, bit, arm]
        for day, files, valid in _trace(
            pair, bit, arm, key, report, ledger, replies, used
        ):
            seed = pair.seed + (4217 if day == 100 else 0)
            for name in pair.names:
                result = row["services"][name]["days"][str(day)]
                where = f"{key}/{name}/{day}"
                _expect(result["valid"], valid, where + "/valid")
                orders = _verify(
                    ledger,
                    name,
                    files[name],
                    _target(pair, bit, name, day),
                    catalog.module(name).jobs(seed),
                    1 if day == 1 else 2,
                    result,
                    valid,
                    where,
                )
                _check_delivery_counts(result, orders, day, where)
                path[name][str(day)] = orders
                days += 1
                if day == 100 and arm == "own":
                    _transfer(pair, bit, name, files[name], ledger, extra, counts)
                    final_services += 1
        for name in pair.names:
            service = row["services"][name]
            strict = all(service["days"][str(d)]["passed"] for d in DAYS)
            _expect(service["strict"], strict, f"{key}/{name}/strict")
            _expect(
                service["latest"],
                service["days"]["100"]["passed"],
                f"{key}/{name}/latest",
            )
        for field in ("strict", "latest"):
            _expect(
                row[field],
                all(row["services"][n][field] for n in pair.names),
                key + "/" + field,
            )
    _expect(len(rows), len(receipts), "path count")
    _expect(sorted(report["log"]), sorted(receipts), "decision log coverage")
    _totals(report)
    if replies is not None:
        _expect(len(used), len(replies), "reply count")
    _expect(len(ledger.used), len(ledger.batches), "batch coverage")
    _expect(len(extra), final_services * len(REPLACEMENTS), "transfer row count")
    _expect(report["transfer"]["total"], final_services, "transfer population")
    _expect(report["transfer"]["service_passes"], counts, "transfer totals")
    return {
        "receipts": receipts,
        "batches": len(ledger.used),
        "jobs": ledger.jobs,
        "service_days": days,
        "transfer_cases": len(extra),
    }


def audit(report, entries, transcript):
    """Check one controller. Scripted controls have recorded actions but no model transcript."""
    try:
        return _audit(report, entries, transcript)
    except (IndexError, KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f"incomplete Relay order evidence: {exc}") from exc
