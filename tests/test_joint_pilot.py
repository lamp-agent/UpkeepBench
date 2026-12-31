import io
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from itertools import chain
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from upkeepbench import joint
from upkeepbench.joint import pilot, policy, prompts
from upkeepbench.lab.catalog import hash_value
from upkeepbench.lab.guest import canonical, parse

IDENTITY = {"server": "offline-test", "weights_sha256": "2" * 64, "device": "cpu"}


def reply(content, finish="stop"):
    return {
        "content": content,
        "finish": finish,
        "usage": {"prompt_tokens": 340, "completion_tokens": 22, "elapsed_ms": 9},
    }


def send(**edits):
    return {
        "action": "send",
        "today": "keep",
        "mode": "keep",
        "to": "keep",
        "due": "keep",
        **{"col_" + key: "keep" for key in prompts.COLUMNS},
        **edits,
    }


def decide(screen, *, margin="visit.margin|margin"):
    # A test participant using only the visible menu, independent of the pilot.
    tools = screen["tools"][0]["action"]
    evidence = screen["evidence"]
    signed = screen["notices"]["signed"] or evidence.get("review") or evidence.get("ask")
    if not signed:
        return {"action": next(k for k in ("review", "ask", "defer") if k in tools)}
    saved = screen["installed"]
    job = saved["jobs"]["owner"]
    answer = send(today=screen["notices"]["one_time"] or "keep")
    if saved["profile"]["owner"] != signed["mode"]:
        answer["mode"] = signed["mode"]
    if job["to"] != signed["to"]:
        answer["to"] = signed["to"]
    if job["due"] != screen["day"]:
        answer["due"] = "today"
    if "scanner" in screen["formats"] and saved["columns"][0] == ["day"]:
        answer.update(
            col_day="visit.date|day",
            col_site="visit.site|site",
            col_minutes="visit.duration|minutes",
            col_margin=margin,
        )
    return answer


def participant(decision=decide):
    def take(index, body):
        visible = parse(body["messages"][1]["content"])
        content = " " + canonical(decision(visible)) + "\n"
        return {"request": hash_value(body), "reply": reply(content)}

    return take


class JointPilotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.design = pilot.plan(["rewind-all", "lost-plain"])
        with (
            patch.object(policy, "controller", side_effect=AssertionError),
            patch.object(policy, "_choose", side_effect=AssertionError),
            patch.object(policy, "choices", side_effect=AssertionError),
            patch.object(policy, "compatible", side_effect=AssertionError),
        ):
            cls.doc, cls.full = pilot.assemble(cls.design, IDENTITY, participant())

    def test_frozen_plan_and_independent_repetition(self):
        plan = pilot.plan()
        self.assertEqual((plan["episodes"], plan["min_calls"], plan["max_calls"]), (13, 91, 195))
        self.assertEqual((plan["context"], plan["slots"], plan["temperature"]), (8192, 1, 0))
        self.assertEqual((plan["seed"], plan["tokens_per_call"]), (1549, 128))
        self.assertEqual(
            plan["protocol"], "80eb78e1510ac52733260436c65fdb15fa029ee1dfee6d7a09b83aa90feebf99"
        )
        for bad in ([], "clean", ["unknown"], ["clean", "clean"]):
            with self.assertRaises(ValueError):
                pilot.plan(bad)
        requests = [row["request"] for row in self.doc["records"]]
        self.assertLess(len(set(requests)), len(requests))
        self.assertEqual(self.doc["usage"]["elapsed_ms"], len(requests) * 9)
        self.assertTrue(all(row["reply"]["content"].startswith(" ") for row in self.doc["records"]))
        self.assertEqual(pilot.inspect(self.doc), self.full)
        self.assertEqual(self.full["summary"]["passed"], 2)
        self.assertEqual(self.full, joint.run(joint.controller("selective"), cases=self.design["cases"]))

    def test_screen_grammar_and_service_agree_for_every_field(self):
        steps = chain.from_iterable(e["steps"] for e in self.full["episodes"])
        for step, row in zip(steps, self.doc["records"], strict=True):
            packet = step["observation"]
            body = prompts.payload(packet)
            self.assertEqual(row["request"], hash_value(body))
            self.assertEqual(body, prompts.payload({**packet, "case": "SECRET", "target": "SECRET"}))
            self.assertNotIn("SECRET", canonical(body))
            if packet["day"] < 22:
                self.assertNotIn("scanner", canonical(body).lower())
                self.assertNotIn("visit.date", canonical(body))
            if "restore" not in packet["actions"]:
                self.assertNotIn("restore", canonical(body).lower())
            self.assertEqual(len(body["messages"]), 2)
            tools = parse(body["messages"][1]["content"])["tools"]
            grammar = body["response_format"]["json_schema"]["schema"]["oneOf"]
            self.assertEqual(set(packet["actions"]), {*tools[0]["action"], "send"})
            for form, schema in zip(tools, grammar, strict=True):
                self.assertFalse(schema["additionalProperties"])
                self.assertEqual(set(form), set(schema["required"]))
                self.assertEqual(form, {k: v["enum"] for k, v in schema["properties"].items()})
                for key, values in form.items():
                    for value in values:
                        choice = {"action": value} if len(form) == 1 else send(**{key: value})
                        action = prompts.decode(reply(canonical(choice)), packet)
                        self.assertTrue(policy.allowed(packet, action))
            self.assertEqual(prompts.decode(row["reply"], packet), step["action"])
            self.assertEqual(prompts.decode(reply(canonical(send())), packet), {"action": "send"})

    def test_missing_records_stay_indistinguishable_until_contact(self):
        def trace(name):
            with joint.Session(name) as session:
                session.apply({"action": "send", "today": "notes"})
                session.apply({"action": "review"})
                before = session.observe()
                self.assertIsNone(before["evidence"]["review"])
                self.assertIsNone(prompts.decode(reply('{"action":"review"}'), before))
                if "ask" not in before["actions"]:
                    self.assertIsNone(prompts.decode(reply('{"action":"ask"}'), before))
                    return prompts.payload(before), None
                session.apply({"action": "ask"})
                return prompts.payload(before), prompts.payload(session.observe())

        notes, plain = trace("lost-notes"), trace("lost-plain")
        self.assertEqual(notes[0], plain[0])
        self.assertNotEqual(notes[1], plain[1])
        self.assertEqual(trace("uncertain-notes"), trace("uncertain-plain"))

    def test_equivalent_and_wrong_edits_run_on_real_jobs(self):
        design = pilot.plan(["rewind-all"])
        _, other = pilot.assemble(
            design, IDENTITY, participant(lambda view: decide(view, margin="margin|visit.margin"))
        )
        self.assertEqual(other["summary"]["passed"], 1)
        first = self.full["episodes"][0]["final"]
        second = other["episodes"][0]["final"]
        self.assertEqual(first["mail"], second["mail"])
        self.assertNotEqual(first["state"]["columns"], second["state"]["columns"])

        def wrong(view):
            action = decide(view)
            if view["day"] == 50 and action["action"] == "send":
                action.update(
                    to="keep", due="keep", mode="keep", col_site="site|visit.site", col_margin="omit"
                )
            return action

        doc, result = pilot.assemble(design, IDENTITY, participant(wrong))
        self.assertEqual(doc["summary"]["invalid"], 0)
        for key in ("peer_failures", "wrong_route", "wrong_payload", "unattended_failures"):
            self.assertGreater(doc["summary"][key], 0)
        columns = next(
            t["state"]["columns"] for t in result["episodes"][0]["final"]["calendar"] if t["day"] == 50
        )
        self.assertEqual(columns[1], ["site", "visit.site"])
        self.assertEqual(len(columns), 3)

    def test_truncation_and_unavailable_actions_are_kept_without_retry(self):
        bad = [
            reply(None),
            reply("{"),
            reply('{"action":"defer","action":"review"}'),
            reply('{"action":"restore"}'),
            reply(canonical(send(to="barn"))),
            reply('{"action":"send"}'),
            reply(canonical(send()), finish="length"),
        ]

        def invalid(index, body):
            return {"request": hash_value(body), "reply": bad[index]}

        doc, run = pilot.assemble(pilot.plan(["clean"]), IDENTITY, invalid)
        self.assertEqual([r["reply"] for r in doc["records"]], bad)
        self.assertEqual(doc["summary"]["invalid"], 7)
        self.assertEqual(doc["summary"]["deferred"], 0)
        self.assertEqual(pilot.inspect(doc), run)

    def test_maximum_calls_are_reachable(self):
        def wait(view):
            tools = view["tools"][0]["action"]
            return {"action": next(k for k in ("ask", "review", "defer") if k in tools)}

        plan = pilot.plan(["clean"])
        doc, _ = pilot.assemble(plan, IDENTITY, participant(wait))
        self.assertEqual(len(doc["records"]), plan["max_calls"])
        self.assertEqual((doc["summary"]["checks"], doc["summary"]["questions"]), (7, 1))

    def test_replay_checks_rehashed_edits(self):
        for edit in (
            lambda x: x["design"].update(seed=99),
            lambda x: x["identity"].update(device="other"),
            lambda x: x["records"][0].update(request="1" * 64),
            lambda x: x["records"][0]["reply"]["usage"].update(completion_tokens=129),
            lambda x: x["records"][0]["reply"]["usage"].update(prompt_tokens=8192),
            lambda x: x["records"][0]["reply"]["usage"].update(prompt_tokens=0),
            lambda x: x["records"][0]["reply"]["usage"].update(completion_tokens=0),
            lambda x: x["records"][0]["reply"].update(content='{"action":"review"}'),
            lambda x: x["records"].pop(),
            lambda x: x["records"].append(x["records"][0]),
            lambda x: x["summary"].update(passed=0),
            lambda x: x.update(result_sha256="0" * 64),
        ):
            changed = deepcopy(self.doc)
            edit(changed)
            changed["digest"] = hash_value({k: v for k, v in changed.items() if k != "digest"})
            with self.assertRaises(ValueError):
                pilot.inspect(changed)

    def test_zero_usage_requires_empty_content_and_positive_input(self):
        packet = self.full["episodes"][0]["steps"][0]["observation"]
        item = reply(None)
        item["usage"].update(completion_tokens=0, elapsed_ms=0)
        self.assertIsNone(prompts.decode(item, packet))
        item["content"] = '{"action":"review"}'
        with self.assertRaisesRegex(ValueError, "token accounting"):
            prompts.decode(item, packet)
        item["usage"]["completion_tokens"] = 1
        self.assertEqual(prompts.decode(item, packet), {"action": "review"})
        item["usage"]["prompt_tokens"] = 0
        with self.assertRaisesRegex(ValueError, "token accounting"):
            prompts.decode(item, packet)

    def test_interrupted_collection_resume_and_export_offline(self):
        calls = []

        def interrupted(port, body):
            if len(calls) == 2:
                calls.append(None)
                raise OSError("connection lost")
            calls.append(hash_value(body))
            return participant()(0, body)["reply"]

        with (
            TemporaryDirectory() as folder,
            patch.object(pilot, "check_server", return_value="test") as server,
            patch.object(pilot, "_call", side_effect=interrupted) as request,
        ):
            root = Path(folder)
            weights, work, out, export = (root / name for name in ("weights", "prefix", "run", "export"))
            weights.write_bytes(b"local fixture")
            args = (pilot.plan(["lost-plain"]), weights, 8118, "cpu", work, out)
            with self.assertRaises(OSError):
                pilot.collect(*args)
            self.assertFalse(out.exists())
            with self.assertRaisesRegex(ValueError, "identical"):
                pilot.collect(pilot.plan(["clean"]), *args[1:])
            weights.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "identical"):
                pilot.collect(*args)
            weights.write_bytes(b"local fixture")
            doc = pilot.collect(*args)
            self.assertEqual([c for c in calls if c], [r["request"] for r in doc["records"]])
            with self.assertRaises(FileExistsError):
                pilot.collect(*args)
            (work / "000001.json").write_bytes(b"{}")
            with self.assertRaisesRegex(ValueError, "damaged"):
                pilot.collect(*args[:-1], root / "another")
            (work / "000001.json").unlink()
            with self.assertRaisesRegex(ValueError, "continuous"):
                pilot.collect(*args[:-1], root / "another")
            server.side_effect = request.side_effect = AssertionError
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                self.assertEqual(pilot.main(["inspect", str(out), "--export", str(export)]), 0)
                self.assertEqual(pilot.main(["inspect", str(out), "--export", str(export)]), 2)
            report = joint.inspect(parse(export.read_bytes()))
            self.assertEqual(hash_value(report), doc["result_sha256"])
