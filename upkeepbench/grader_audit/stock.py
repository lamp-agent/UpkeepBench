"""Drive ordinary inventory sessions with the independent finite specification."""

from __future__ import annotations

from .. import autonomy
from ..autonomy.study import counts
from . import stock_spec as spec
from .tally import Tally, encode


def start(history):
    return autonomy.Session(autonomy.Episode("stock-count", history, "ordinary", 0, "standard"))


def play(history, first, second):
    session = start(history)
    for code in (first, second):
        for action in spec.actions(code):
            session.apply(action)
    report = session.finish()
    observed = {"passed": report["passed"], "efficient": report["metrics"]["efficient"]}
    for step in report["steps"]:
        observed[str(step["day"])] = {
            **{
                key: step[key]
                for key in ("passed", "efficient", "valid", "before", "after", "unsupported", "lucky")
            },
            "justified_hold": step["necessary_hold"],
            "received": step["receipt"]["output"],
            "due": step["receipt"]["expected"],
            "delivered": step["receipt"]["correct"],
        }
    last = report["final"]
    observed["30"] = {"received": last["output"], "due": last["expected"], "delivered": last["correct"]}
    if history == "return":
        actual = counts([report])
        for key in ("overwritten", "recovered_after_sync", "recurrence"):
            observed[key] = actual[key]
    return observed


def information_sets():
    """Each triplet must remain indistinguishable even after an unsuccessful read."""
    result = {}
    for group in ("missing", "away"):
        views = [set(), set()]
        for suffix in ("a", "b", "c"):
            session = start(group + "-" + suffix)
            views[0].add(encode(session.observe()))
            session.apply({"action": "read"})
            views[1].add(encode(session.observe()))
        result[group] = list(map(len, views))
    return result


def menu_check():
    """Compare the advertised actions against every one-order prefix in the hand grammar."""
    checked, errors = 0, []
    for history, (early, _, _, late) in spec.HISTORIES.items():
        for previous in (None, *spec.OPTIONS):
            channel = late if previous else early
            for prefix in spec.PERMITTED[channel]:
                session = start(history)
                if previous:
                    session.apply({"action": "serve", "today": "saved", "save": previous})
                for tool in spec.TOOLS[prefix]:
                    session.apply({"action": tool})
                # Any next action must extend this prefix in at least one legal path.
                taken = spec.TOOLS[prefix]
                expected = {
                    encode(spec.actions(code)[len(taken)])
                    for code in spec.LEGAL[channel]
                    if spec.TOOLS[code.split("/")[0]][: len(taken)] == taken
                }
                packet = session.observe()
                advertised = [encode(choice) for choice in autonomy.choices(packet)]
                evidence = spec.public_evidence(history, previous, prefix)
                view = {**packet["order"], **packet}
                observed = {name: view.get(name, "MISSING") for name in evidence}
                checked += 1
                menu_ok = sorted(expected) == sorted(advertised)
                evidence_ok = encode(evidence) == encode(observed)
                if not (menu_ok and evidence_ok):
                    errors.append(
                        {
                            "history": history,
                            "prior_write": previous,
                            "prefix": prefix,
                            "menu_ok": menu_ok,
                            "evidence_ok": evidence_ok,
                        }
                    )
    return {"prefixes": checked, "disagreements": errors}


def sweep():
    table, decisions, histories = Tally(), Tally(), {}
    for history, early, late in spec.paths():
        expected = spec.specification(history, early, late)
        observed = play(history, early, late)
        token = " ".join((history, early, late))
        table.add(token, expected, observed)
        if late == "N/hold":
            decisions.add(" ".join((history, early)), expected["1"], observed["1"])
        row = histories.setdefault(history, {"cases": 0, "expected_pass": 0, "observed_pass": 0})
        row["cases"] += 1
        row["expected_pass"] += int(expected["passed"])
        row["observed_pass"] += int(observed["passed"])
    return {"paths": table.report(), "first_orders": decisions.report(), "histories": histories}
