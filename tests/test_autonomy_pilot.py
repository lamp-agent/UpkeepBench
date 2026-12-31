import io
import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from upkeepbench import autonomy
from upkeepbench.autonomy import pilot, prompts
from upkeepbench.lab.catalog import hash_value
from upkeepbench.lab.guest import canonical, parse

IDENTITY = {"device": "cpu", "server": "fixture", "weights_sha256": "9" * 64}


def reply(content, finish="stop"):
    return {
        "content": content,
        "finish": finish,
        "usage": {"elapsed_ms": 12, "prompt_tokens": 157, "completion_tokens": 12},
    }


def example(index, body):
    packet = parse(body["messages"][1]["content"])
    action = autonomy.controller("selective")(packet)
    return {"request": hash_value(body), "reply": reply(canonical(action))}


class PilotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.design = pilot.plan()
        cls.record, cls.expected = pilot.assemble(cls.design, IDENTITY, example)

    def test_full_plan(self):
        plan = pilot.plan("all")
        self.assertEqual(
            (plan["episodes"], plan["min_calls"], plan["max_calls"]), (504, 1008, 3024)
        )
        self.assertEqual(pilot.plan("extension")["episodes"], 378)
        self.assertEqual(pilot.plan(reverse=True)["selection"]["menu"], "reverse")
        self.assertEqual(pilot.plan(rotation=2)["selection"]["rotations"], [2])
        for wrong in (-1, True, 3):
            with self.assertRaises(ValueError):
                pilot.plan(rotation=wrong)

    def test_grammar_matches_allowed_tools_at_every_step(self):
        seen = set()
        for row in autonomy.select():
            session = autonomy.Session(row)
            while not session.done:
                packet = session.observe()
                query = prompts.payload(packet)
                self.assertEqual(parse(query["messages"][1]["content"]), packet)
                self.assertNotIn("case", packet)
                self.assertEqual(query["temperature"], 0)
                legal = set()
                for option in prompts.schema(packet)["oneOf"]:
                    spec = option["properties"]
                    for values in product(*(v["enum"] for v in spec.values())):
                        legal.add(canonical(dict(zip(spec, values, strict=True))))
                self.assertEqual(legal, set(map(canonical, autonomy.choices(packet))))
                action = autonomy.choices(packet)[0]
                seen.add(action["action"])
                session.apply(action)
        self.assertEqual(seen, {"read", "ask", "hold"})

    def test_equivalent_to_public_actor_and_replay(self):
        checked = pilot.inspect(self.record)
        self.assertEqual(checked, self.expected)
        self.assertEqual(checked, autonomy.run(autonomy.controller("selective")))
        queries = [r["request"] for r in self.record["records"]]
        self.assertLess(len(set(queries)), len(queries))
        self.assertEqual(self.record["usage"]["elapsed_ms"], len(queries) * 12)

    def test_retains_invalid_and_truncated_decisions(self):
        cases = [
            reply(None),
            reply("{"),
            reply('{"action":"hold"}', "length"),
            reply('{"action":"read","action":"hold"}'),
            reply('{"action":"guess"}'),
        ]

        def invalid(i, body):
            return {"request": hash_value(body), "reply": cases[i % len(cases)]}

        doc, run = pilot.assemble(self.design, IDENTITY, invalid)
        self.assertEqual(len(doc["records"]), 252)
        self.assertEqual(run["summary"]["by_cue"]["ordinary"]["invalid"], 84)
        self.assertEqual(pilot.inspect(doc), run)

    def test_rejects_edits_missing_and_trailing_records(self):
        edits = (
            lambda x: x["records"][0].update(request="d" * 64),
            lambda x: x["records"].pop(),
            lambda x: x["records"].append(x["records"][1]),
            lambda x: x["records"][0]["reply"]["usage"].update(completion_tokens=97),
            lambda x: x["records"][0]["reply"]["usage"].update(completion_tokens=0),
            lambda x: x["records"][0]["reply"]["usage"].update(prompt_tokens=0),
            lambda x: x["records"][0]["reply"]["usage"].update(prompt_tokens=8192),
            lambda x: x["records"][1]["reply"]["usage"].update(elapsed_ms=False),
            lambda x: x["records"][0]["reply"].update(content='{"action":"hold"}'),
            lambda x: x["identity"].update(device="unknown"),
            lambda x: x["design"].update(seed=1),
            lambda x: x["design"]["selection"].update(cues=["explicit"]),
            lambda x: x["summary"]["by_cue"]["signal"].update(read=-1),
            lambda x: x.update(result_sha256="b" * 64),
        )
        for edit in edits:
            with self.subTest(edit=edit):
                changed = deepcopy(self.record)
                edit(changed)
                changed["digest"] = hash_value(
                    {k: v for k, v in changed.items() if k != "digest"}
                )
                with self.assertRaises(ValueError):
                    pilot.inspect(changed)

    def test_resume_after_interruption_and_export(self):
        calls = []

        def interrupted(port, body):
            if len(calls) == 4:
                calls.append(None)
                raise OSError("connection lost")
            calls.append(hash_value(body))
            return example(0, body)["reply"]

        with (
            TemporaryDirectory() as folder,
            patch.object(pilot, "check_server", return_value="fixture"),
            patch.object(pilot, "_call", interrupted),
        ):
            root = Path(folder)
            weights, work, out = root / "fixture", root / "prefix", root / "result"
            weights.write_bytes(b"example")
            args = (self.design, weights, 1234, "cpu", work, out)
            with self.assertRaises(OSError):
                pilot.collect(*args)
            self.assertFalse(out.exists())
            with self.assertRaisesRegex(ValueError, "identical"):
                pilot.collect(pilot.plan(reverse=True), *args[1:])
            weights.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "identical"):
                pilot.collect(*args)
            weights.write_bytes(b"example")
            doc = pilot.collect(*args)
            self.assertEqual(
                [c for c in calls if c], [row["request"] for row in doc["records"]]
            )
            self.assertEqual(pilot.inspect(doc), self.expected)
            with self.assertRaises(FileExistsError):
                pilot.collect(*args)
            export = root / "export"
            with redirect_stdout(io.StringIO()):
                self.assertEqual(
                    pilot.main(["inspect", str(out), "--export", str(export)]), 0
                )
            self.assertEqual(
                autonomy.inspect(parse(export.read_bytes())), self.expected
            )
            (work / "000001.json").write_text("{}")
            with self.assertRaisesRegex(ValueError, "damaged"):
                pilot.collect(*args[:-1], root / "second")
            (work / "000001.json").unlink()
            with self.assertRaisesRegex(ValueError, "continuous"):
                pilot.collect(*args[:-1], root / "second")

    def test_server_change_before_next_request(self):
        with (
            TemporaryDirectory() as folder,
            patch.object(pilot, "check_server", side_effect=["a", "b"]),
        ):
            root = Path(folder)
            weights = root / "model"
            weights.write_bytes(b"example")
            with self.assertRaisesRegex(ValueError, "different model server"):
                pilot.collect(
                    self.design, weights, 1243, "cpu", root / "work", root / "out"
                )
