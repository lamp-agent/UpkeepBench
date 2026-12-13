"""Offline fixture checks. Programs are parsed as ASTs only, never executed."""
import ast
from collections import Counter
from dataclasses import asdict
from datetime import date, datetime, timedelta
from importlib import import_module
from itertools import product
from operator import itemgetter
import random
import sys
import unittest

from upkeepbench.continuity.spec import App, BITS, Job, files, index
from upkeepbench.lab.guest import canonical, parse


NAMES = ("trips", "pantry", "calendar_slots", "podcasts", "library", "garden", "lessons", "photos")
PANEL = (601, 1907, 3761)
SEEDS = (*PANEL, 0, -13, 307, 2**80 + 17, *random.Random(19).sample(range(10**7), 8))


def build(name, seed):
    return import_module("upkeepbench.continuity." + name).build(seed)


def mutable_ids(value):
    if isinstance(value, dict):
        yield id(value)
        value = value.values()
    elif isinstance(value, list):
        yield id(value)
    elif not isinstance(value, tuple):
        return
    for child in value:
        yield from mutable_ids(child)


def future(app, user, revision):
    jobs = [job for job in app.jobs if job.user == user]
    return tuple(canonical(job.outputs[revision]) for job in jobs[1:])


class AppTests(unittest.TestCase):
    def test_repeatable_seeds_and_isolated_builds(self):
        for name in NAMES:
            stable = build(name, 0)
            seen = set()
            for seed in SEEDS:
                with self.subTest(name=name, seed=seed):
                    state = random.getstate()
                    app = build(name, seed)
                    build(name, seed + 1)
                    again = build(name, seed)
                    self.assertEqual(random.getstate(), state)
                    self.assertEqual(app, again)
                    self.assertEqual(canonical(asdict(app)), canonical(asdict(again)))
                    self.assertEqual((app.skills, app.task, app.rules),
                                     (stable.skills, stable.task, stable.rules))
                    seen.add(canonical([j.request for j in app.jobs]))

                    def owners(a):
                        for user in a.users:
                            jobs = tuple((j.request, j.outputs) for j in a.jobs if j.user == user)
                            yield set(mutable_ids((a.memory[user], a.bindings[user], jobs)))

                    first, second = owners(app)
                    self.assertTrue(first.isdisjoint(second))
                    self.assertTrue((first | second).isdisjoint(set().union(*owners(again))))
            self.assertGreater(len(seen), 1, name)

    def test_two_revisions_parse_as_distinct_standard_library_programs(self):
        for name in NAMES:
            with self.subTest(name=name):
                app = build(name, 307)
                self.assertEqual(len(app.skills), 2)
                self.assertEqual(len(app.rules), 2)
                self.assertNotEqual(*app.rules)
                self.assertTrue(all(t.strip() for t in (app.task, *app.rules)))
                trees = [ast.parse(text, filename=f"{name}-{i}.py") for i, text in enumerate(app.skills)]
                self.assertNotEqual(*map(ast.dump, trees))
                for tree in trees:
                    imports, reads, prints = set(), [], []
                    for node in ast.walk(tree):
                        if isinstance(node, ast.Import):
                            imports.update(a.name.split(".")[0] for a in node.names)
                        if isinstance(node, ast.ImportFrom):
                            self.assertEqual(node.level, 0)
                            imports.add(node.module.split(".")[0])
                        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                            if node.func.id == "open":
                                reads.append(ast.literal_eval(node.args[0]))
                                self.assertEqual(len(node.args), 1)
                                self.assertTrue(all(k.arg == "encoding" for k in node.keywords))
                            if node.func.id == "print":
                                prints.append(node)
                    self.assertTrue({"sys", "json"} <= imports <= sys.stdlib_module_names)
                    self.assertCountEqual(reads, ("memory.json", "bindings.json"))
                    self.assertEqual(len(prints), 1)
                    self.assertEqual(ast.unparse(prints[0].args[0].func), "json.dumps")
                    self.assertTrue(any(isinstance(n, ast.Attribute) and ast.unparse(n) == "sys.stdin"
                                        for n in ast.walk(tree)))

    def test_profiles_examples_and_future_identifiability(self):
        for name, seed in product(NAMES, SEEDS):
            with self.subTest(name=name, seed=seed):
                app = build(name, seed)
                self.assertIsInstance(app, App)
                self.assertEqual(app.name, name)
                self.assertEqual(len(app.users), 2)
                self.assertEqual(len(set(app.users)), 2)
                self.assertEqual(Counter(j.user for j in app.jobs), {u: 3 for u in app.users})
                self.assertEqual(len({canonical(j.request) for j in app.jobs}), len(app.jobs))
                for group in (app.memory, app.bindings):
                    self.assertEqual(set(group), set(app.users))
                    for current, alternate in group.values():
                        self.assertEqual(current.keys(), alternate.keys())
                        self.assertNotEqual(canonical(current), canonical(alternate))
                self.assertEqual(len({canonical(v) for pair in app.bindings.values() for v in pair}), 4)
                for job in app.jobs:
                    self.assertIsInstance(job, Job)
                    self.assertEqual(job.request["user"], job.user)
                    self.assertEqual(parse(canonical(job.request)), job.request)
                    self.assertEqual(len(job.outputs), 8)
                    self.assertEqual(parse(canonical(job.outputs)), list(job.outputs))
                    self.assertTrue(set(mutable_ids(job.request)).isdisjoint(mutable_ids(job.outputs)))
                for user in app.users:
                    # Some individual probes intentionally collapse rules or preferences.
                    self.assertEqual(len({future(app, user, i) for i in range(8)}), 8, user)

    def test_all_mixed_backups_are_distinct_and_user_local(self):
        self.assertEqual(BITS, tuple(product((0, 1), repeat=5)))
        for name, seed in product(NAMES, (*PANEL, -5)):
            with self.subTest(name=name, seed=seed):
                app = build(name, seed)
                snapshots, answers = {}, {}
                for bits in BITS:
                    program, p0, r0, p1, r1 = bits
                    snapshot = snapshots[bits] = files(app, bits)
                    self.assertEqual(set(snapshot), {"skill.py", "memory.json", "bindings.json"})
                    self.assertEqual(snapshot["skill.py"], app.skills[program])
                    for group, pair in (("memory", (p0, p1)), ("bindings", (r0, r1))):
                        expected = {u: getattr(app, group)[u][b] for u, b in zip(app.users, pair)}
                        self.assertEqual(snapshot[group + ".json"], canonical(expected))
                    revisions = tuple(index(app, bits, u) for u in app.users)
                    self.assertEqual(revisions, (4 * program + 2 * p0 + r0, 4 * program + 2 * p1 + r1))
                    answers[bits] = tuple(future(app, u, i) for u, i in zip(app.users, revisions))
                self.assertEqual(len(set(map(canonical, snapshots.values()))), 32)
                self.assertEqual(len(set(answers.values())), 32)
                copy = files(app, BITS[0])
                copy.clear()
                self.assertEqual(files(app, BITS[0]), snapshots[BITS[0]])
                for bits in BITS:
                    for bit, filename in enumerate(("skill.py", "memory.json", "bindings.json",
                                                    "memory.json", "bindings.json")):
                        other = tuple(b ^ (i == bit) for i, b in enumerate(bits))
                        changed = {k for k, v in snapshots[bits].items() if v != snapshots[other][k]}
                        self.assertEqual(changed, {filename})
                        for i in range(2):
                            affected = bit == 0 or i == (bit - 1) // 2
                            self.assertEqual(answers[bits][i] != answers[other][i], affected)

    def test_invalid_backups_and_unknown_user(self):
        app = build("trips", 42)
        for bits in ((), (0,) * 4, (0,) * 6, (0, 0, 1, -1, 0), (2, 0, 0, 0, 0)):
            with self.assertRaises(ValueError):
                files(app, bits)
        with self.assertRaises(ValueError):
            index(app, BITS[0], "absent")


class AnswerTableTests(unittest.TestCase):
    """Cross-check the hand-authored tables from request data, independent of skill text."""

    def test_every_answer_matches_its_program_preference_and_route(self):
        for name, seed in product(NAMES, SEEDS):
            app = build(name, seed)
            derive = getattr(self, name)
            for pos, job in enumerate(app.jobs):
                with self.subTest(name=name, seed=seed, job=pos, user=job.user):
                    choices = product((0, 1), app.memory[job.user], app.bindings[job.user])
                    expected = tuple(derive(job.request, *choice) for choice in choices)
                    self.assertEqual(canonical(job.outputs), canonical(expected))

    @staticmethod
    def trips(q, live, pref, route):
        reminders = []
        for leg in q["transfers"]:
            times = [datetime.fromisoformat(stop["estimate"] if live and "estimate" in stop
                                            else stop["scheduled"])
                     for stop in (leg["arrival"], leg["departure"])]
            gap = (times[1] - times[0]) // timedelta(minutes=1)
            slack = gap - leg["walk_minutes"] - pref["extra_minutes"]
            when = times[0] + timedelta(minutes=max(slack, 0))
            reminders.append(dict(station=leg["station"], train=leg["onward"],
                                  at=when.isoformat(timespec="minutes"), tight=slack < 0))
        return dict(calendar=route["calendar"], reminders=reminders)

    @staticmethod
    def pantry(q, next_visit, pref, route):
        cutoff = date.fromisoformat(q["next_pickup" if next_visit else "pickup"])
        lots = q["pantries"][route["pantry"]]
        order = []
        for item, target in sorted(pref["target_units"].items()):
            have = sum(lot["units"] for lot in lots
                       if lot["item"] == item and date.fromisoformat(lot["best_by"]) >= cutoff)
            if have < target:
                order.append(dict(item=item, packs=-((have - target) // q["units_per_pack"][item])))
        return order

    @staticmethod
    def calendar_slots(q, tentative, pref, route):
        def span(event):
            def minute(key):
                hour, m = map(int, event[key].split(":"))
                return 60 * hour + m
            return range(minute("start"), minute("end"))

        occupied = set()
        for event in q["personal"] + q["rooms"][route["room"]]:
            if event["status"] == "confirmed" or tentative and event["status"] == "tentative":
                occupied.update(span(event))
        available = [s for s in q["offers"] if occupied.isdisjoint(span(s))
                     and (span(s).start < 720) == (pref["period"] == "morning")]
        if available:
            return dict(date=q["date"], room=route["room"], **min(available, key=itemgetter("start")))

    @staticmethod
    def podcasts(q, resume, pref, route):
        positions = q["positions"][route["player"]]
        pending = [(ep["id"], positions.get(ep["id"], 0), ep["minutes"]) for ep in q["episodes"]]
        queue, used = [], 0
        for group in ((True, False) if resume else (None,)):
            for code, start, length in pending:
                if group is not None and bool(start) != group:
                    continue
                if start < length and used + length - start <= pref["minutes"]:
                    queue.append(dict(episode=code, start_minute=start))
                    used += length - start
        return queue

    @staticmethod
    def library(q, extra_renewal, pref, route):
        events = []
        for book in sorted(q["loans"], key=itemgetter("due", "title")):
            must_return = book["holds"] or book["finished"] or book["renewals"] > extra_renewal
            when = date.fromisoformat(book["due"]) - timedelta(days=pref["notice_days"])
            events.append(dict(title=book["title"], action="return" if must_return else "renew",
                               date=when.isoformat()))
        return dict(calendar=route["calendar"], events=events)

    @staticmethod
    def garden(q, shortest, pref, route):
        fields = ("due_in_days", "minutes")
        rank = itemgetter(*(fields[::-1] if shortest else fields))
        return [c["name"] for c in sorted(q["plots"][route["plot"]], key=rank)
                if c["minutes"] <= pref["minutes_per_chore"] and not c["done"]]

    @staticmethod
    def lessons(q, hardest, pref, route):
        cards = [c for c in q["cards"] if c["due"] <= q["today"]]
        # Two stable passes preserve the source order under ties in both fields.
        columns = (("lapses", True), ("due", False))
        for key, reverse in (columns[::-1] if hardest else columns):
            cards.sort(key=itemgetter(key), reverse=reverse)
        return dict(deck=route["deck"], review=[c["word"] for c in cards][:pref["session_limit"]])

    @staticmethod
    def photos(q, written, pref, route):
        unique = {}
        for scan in q["scans"]:
            unique.setdefault(scan["print_id"], scan)
        counts, paths = Counter(), []
        for scan in unique.values():
            raw = scan["written_date"] if written and "written_date" in scan else q["envelope_date"]
            fields = dict(zip(pref["date_order"], map(int, raw.split("/"))))
            day = date(fields["Y"], fields["M"], fields["D"])
            name = "-".join(scan["caption"].split()).lower()
            counts[day, name] += 1
            n = counts[day, name]
            target = f"{route['folder']}/{day.year}/{day}_{name}" + ("" if n == 1 else f"-{n}")
            paths.append(dict(source=scan["source"], path=target + ".tif"))
        return dict(files=paths)
