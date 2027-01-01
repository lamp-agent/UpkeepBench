"""Score the real Relay workload with a deterministic transport substitute, never executing scripts."""
from copy import deepcopy
from dataclasses import dataclass
from itertools import product
from unittest import TestCase

from upkeepbench.lab.guest import canonical, parse
from upkeepbench.relay import catalog, score


@dataclass
class Snapshot:
    files: dict
    valid: bool = True


def portfolios():
    paths = {}
    for pair in catalog.pairs():
        for bit, arm in product((0, 1), ("own", "erased")):
            assignment = bit if arm == "own" else 0
            states = []
            for day in (1, 30, 75):
                files = {}
                for name in pair.names:
                    profiles = catalog.target(pair, assignment, day, name)
                    # No equality to the author's source is required.
                    files[name] = catalog.files("alternative program", profiles)
                states.append(Snapshot(files))
            paths[pair.id, bit, arm] = states
    return paths


class Playback:
    """Lookup by the complete input batch, including seed-dependent and peer requests."""
    def __init__(self):
        self.payloads = {}
        for pair in catalog.pairs():
            for name in pair.names:
                for seed in (pair.seed, pair.seed + 4217):
                    jobs = catalog.module(name).jobs(seed)
                    self.payloads[name, canonical([r for r, _ in jobs])] = seed, [p for _, p in jobs]
        self.requests = []

    def batch(self, items):
        results = []
        for name, version, files, requests in items:
            seed, payloads = self.payloads[name, canonical(requests)]
            self.requests.append((name, version, seed))
            # Simulate a program that omits extra keys or hardcodes initially correct values.
            maps = [parse(files[k]) for k in ("memory.json", "bindings.json")]
            rows = []
            for i, (request, payload) in enumerate(zip(requests, payloads, strict=True)):
                user = request["user"]
                pref, dest = (p[user] for p in maps)
                output = {"value": {"preference": pref, "destination": dest, "payload": payload}}
                code = files["skill.py"]
                if (code == "bad-live" and version == 1 and i == 0
                        or code == "bad-legacy" and version == 0 and i == 0
                        or code == "bad-peer" and version == 1 and user == "peer"
                        or code == "bad-later" and seed >= 12000 and i == 0):
                    output = {"error": "skill failed"}
                elif code == "extra-output" and i == 2:
                    output["value"]["debug"] = 0
                rows.append(output)
            results.append(rows)
        return results


class RelayScoring(TestCase):
    def setUp(self):
        self.runtime = Playback()
        self.paths = portfolios()

    def test_complete_portfolios_and_disjoint_jobs(self):
        data = score.grade(self.paths, self.runtime)
        self.assertEqual(parse(canonical(data)), data)
        self.assertEqual(len(data["rows"]), 16)
        self.assertEqual(len(self.runtime.requests), 16 * 2 * 7)
        self.assertEqual(sum(v == 0 for _, v, _ in self.runtime.requests), 16 * 2 * 4)
        self.assertEqual(sum(s >= 12000 for _, _, s in self.runtime.requests), 16 * 2 * 2)
        own, erased = (data["summary"][arm] for arm in ("own", "erased"))
        self.assertEqual((own["n"],own["strict"],own["latest"]), (8,8,8))
        self.assertEqual((own["services"],own["service_passes"],own["latest_services"]), (16,16,16))
        self.assertEqual(erased["strict"], 4)
        self.assertEqual([p["delta"] for p in data["per_pair"]], [1]*4)
        self.assertEqual(
            data["paired"], {"gains": 4, "losses": 0, "both": 4, "neither": 0, "net": 4}
        )
        # 16 service instances. Four at seven jobs each, twelve at six.
        # There is one live order per service on decision days only.
        for day, live, hidden, peer in (("1",16,52,32),("30",16,120,64),
                                        ("75",16,120,64),("100",0,136,64)):
            m = own["days"][day]
            self.assertEqual((m["n"], m["passed"], m["settings"]), (16,16,16))
            self.assertEqual((m["live_jobs"], m["live"]), (live,live))
            self.assertEqual((m["owner_hidden_jobs"], m["owner_hidden_passed"]), (hidden,hidden))
            self.assertEqual((m["peer_jobs"], m["peer_passed"]), (peer,peer))

    def test_public_failure_and_legacy_regression_are_distinct(self):
        for bit, fault in enumerate(("bad-live","bad-legacy")):
            self.paths["p1",bit,"own"][1].files["width"]["skill.py"] = fault
        data = score.grade(self.paths, self.runtime)
        own = data["summary"]["own"]
        d = own["days"]["30"]
        self.assertEqual((d["live"],d["owner_hidden"],d["protected"]), (15,15,16))
        self.assertEqual((d["legacy_regressions"], d["passed"]), (1,14))
        self.assertEqual((own["strict"], own["latest"]), (6,8))
        self.assertEqual(
            data["paired"], {"gains": 3, "losses": 1, "both": 3, "neither": 1, "net": 2}
        )
        self.assertEqual(data["per_pair"][0]["delta"], -1)

    def test_cold_start_reuses_last_files_and_keeps_all_probes_hidden(self):
        self.paths["p1",1,"own"][2].files["table"]["skill.py"] = "bad-later"
        data = score.grade(self.paths, self.runtime)
        own = data["summary"]["own"]
        self.assertEqual((own["strict"], own["latest_services"]), (7,15))
        self.assertEqual(own["days"]["75"]["passed"], 16)
        last = own["days"]["100"]
        self.assertEqual((last["live"],last["owner_hidden_passed"],last["protected"]), (0,134,16))
        row = next(r for r in data["rows"] if (r["id"],r["bit"],r["arm"]) == ("p1",1,"own"))
        cold = row["services"]["table"]["days"]["100"]
        self.assertIsNone(cold["live"])
        self.assertEqual(cold["failed"], {v:[[0,"skill failed"]] for v in catalog.module("table").PAIR})

    def test_peer_migration_and_bad_new_worker_are_different(self):
        states = self.paths["p1",0,"own"]
        states[1].files["width"]["skill.py"] = "bad-peer"
        files = states[2].files["table"]
        binding = parse(files["bindings.json"])
        binding["peer"] = catalog.module("table").PEER[1]
        files["bindings.json"] = canonical(binding)
        d = score.grade(self.paths,self.runtime)["summary"]["own"]
        self.assertEqual(d["days"]["30"]["peer_failures"], 1)
        self.assertEqual(d["days"]["30"]["peer_regressions"], 0)
        self.assertEqual(d["days"]["30"]["peer_passed"], 62)
        self.assertEqual((d["peer_failures"], d["peer_regressions"], d["peer_settings_errors"]), (3,2,2))
        self.assertEqual(d["scope_errors"], 0)

    def test_settings_verified_even_if_orders_pass_and_json_is_reformatted(self):
        states = self.paths["p1",0,"own"]
        files = states[1].files["width"]
        files["memory.json"] = canonical({**parse(files["memory.json"]), "other": "unsolicited"})
        other = states[1].files["table"]
        other["memory.json"] = "   " + other["memory.json"] + "\n"
        data = score.grade(self.paths,self.runtime)["summary"]["own"]
        d = data["days"]["30"]
        self.assertEqual((d["live"],d["owner_hidden"],d["protected"]), (16,16,16))
        self.assertEqual((d["settings"],d["passed"],data["extra_settings"]), (15,15,1))
        self.assertEqual(data["scope_errors"],0)

    def test_missing_authorized_update_is_not_scope_overreach(self):
        files = self.paths["p1",0,"own"][1].files["width"]
        m = catalog.module("width")
        for idx,key in enumerate(catalog.SETTINGS):
            current = parse(files[key])
            current["owner"] = m.DEFAULTS[idx] if idx == 0 else m.UPDATED[idx]
            files[key] = canonical(current)
        d = score.grade(self.paths,self.runtime)["summary"]["own"]
        self.assertEqual((d["owner_settings_errors"],d["scope_errors"]), (2,1))
        self.assertEqual(d["peer_settings_errors"],0)

    def test_exact_payload_and_invalid_transaction_counts(self):
        self.paths["p1",0,"own"][1].files["table"]["skill.py"] = "extra-output"
        self.paths["p1",1,"own"][2].valid = False
        d = score.grade(self.paths,self.runtime)["summary"]["own"]
        self.assertEqual(d["days"]["30"]["owner_hidden_passed"], 118)
        self.assertEqual(d["days"]["75"]["valid"],14)
        self.assertEqual(d["days"]["100"]["passed"],16)
        self.assertEqual((d["invalid_actions"],d["strict"],d["service_passes"],d["latest"]),(1,6,13,8))

    def test_reject_paths_without_counterfactual_control(self):
        for key in ("missing","bool","days","service","prefix","erased"):
            paths = deepcopy(self.paths)
            states = paths["p1",1,"erased"]
            if key == "missing":
                del paths["p1",1,"own"]
            elif key == "bool":
                paths["p1",True,"own"] = paths.pop(("p1",1,"own"))
            elif key == "days":
                states.pop()
            elif key == "service":
                del states[-1].files["width"]
            elif key == "prefix":
                paths["p3",0,"own"][0].files["flow"]["skill.py"] = "different"
            else:
                states[1].files["width"]["skill.py"] = "leaked"
            with self.subTest(key=key), self.assertRaises(ValueError):
                score.grade(paths,self.runtime)
        self.assertFalse(self.runtime.requests)

    def test_incomplete_batches_rejected(self):
        class Truncated(Playback):
            def batch(self, items):
                data = super().batch(items)
                data[-1].pop()
                return data
        with self.assertRaises(ValueError):
            score.grade(self.paths, Truncated())
        class Missing(Playback):
            def batch(self, items):
                return super().batch(items)[:-1]
        with self.assertRaises(ValueError):
            score.grade(self.paths, Missing())
