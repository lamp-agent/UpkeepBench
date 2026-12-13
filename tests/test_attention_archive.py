"""Replay analysis, pricing errors, masked branches and the public letter exchange."""
from copy import deepcopy
from fractions import Fraction
from io import BytesIO
from unittest import TestCase
from unittest.mock import patch

from examples.attention_client import decide
from upkeepbench.attention import archive, contrast_calls, desks, protocol, score, stress, study, pilot, twins
from upkeepbench.lab.guest import canonical, parse
from upkeepbench.watch.study import read


class AttentionScoring(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.grades = desks.load()
        cls.bounds, cls.uniform = score.limits(cls.grades)
        cls.spec = study.frozen()

    def test_across_desk_ceiling_and_exact_random_rule(self):
        ceiling = self.bounds["oracle"]
        self.assertEqual([ceiling[k] for k in ("hold","blind","adaptive","free")],
                         [524,1044,1087,1125])
        self.assertEqual(self.uniform, Fraction(11153,12))
        for key, expected in (("large",768), ("pilot",1072), ("granite",632)):
            self.assertEqual(self.bounds[key]["adaptive"], expected)
        # Choosing uniformly among all affordable jobs gives a zero expectation
        # here, distinct from choosing only jobs with a positive expected gain.
        self.assertEqual(score.random_gain((2,2,4,4), ((-1,), (1,), (0,7), (9,)), 2), 0)

    def test_reject_clairvoyant_or_unaffordable_plans(self):
        paths = score.controls("hold")
        paths["01", (1,1)] = ("book A", "close")
        with self.assertRaisesRegex(ValueError,"unobserved"):
            score.evaluate(paths, self.grades, self.bounds)
        for bits in protocol.WORLDS:
            paths["01", bits] = ("read A", "book B", "book A", "close")
        with self.assertRaisesRegex(ValueError,"invalid"):
            score.evaluate(paths, self.grades, self.bounds)

    def test_invalid_action_preserves_prior_commitments(self):
        paths = score.controls("hold")
        for bits in protocol.WORLDS:
            paths["01", bits] = ("book B", "invalid")
        result = score.evaluate(paths, self.grades, self.bounds)
        self.assertEqual((result["points"],result["bookings"],result["spent"]), (544,4,12))
        self.assertEqual(result["invalid_paths"], 4)
        self.assertEqual(result["loss"]["book"], 4)
        self.assertEqual(sum(result["loss"].values()), 1087 - 544)

    def test_invalid_responses_are_terminal(self):
        for raw in (None, "{}", '{"action":"book A","action":"book B"}', '{"action":"read B"}'):
            def ask(tag, prompt):
                return dict(content=raw, finish="stop",
                            usage=dict(completion_tokens=0,prompt_tokens=0,elapsed_ms=0))
            log, paths = protocol.play(protocol.boards()[0], ask)
            self.assertEqual(len(log), 1)
            self.assertEqual(set(paths.values()), {("invalid",)})

    def test_granite_primary_replays_and_opportunity_losses_add_up(self):
        raw = read(study.ROOT / "granite.json")
        paths = study.replay(raw, "granite", self.spec)
        result = score.evaluate(paths["primary"], self.grades, self.bounds)
        self.assertEqual((result["points"], result["bookings"], result["reads"]), (855,77,90))
        self.assertEqual(result["loss"], dict(read=98,book=134,invalid=0,close=0))
        self.assertEqual(result["by_desk"]["granite"]["points"],359)
        for key in ("rotated","structured"):
            other = score.evaluate(paths[key], self.grades, self.bounds)
            self.assertEqual(other["points"] + sum(other["loss"].values()),1087)
        for change in ("tag","request","identity","extra","finish","usage"):
            bad = deepcopy(raw)
            if change in ("tag","request"):
                bad["rows"][0][change] = "changed"
            elif change == "identity":
                bad["identity"]["slots"] = 2
            elif change == "extra":
                bad["rows"].append(raw["rows"][0])
            elif change == "finish":
                bad["rows"][0]["record"]["finish"] = "length"
            else:
                bad["rows"][0]["record"]["usage"]["completion_tokens"] = 2048
            with self.assertRaises(ValueError):
                study.replay(bad,"granite",self.spec)

    def test_pilot_replays_with_no_telemetry(self):
        source = read(study.ROOT/"pilot.json")
        paths = pilot.replay(source,self.spec)
        result = score.evaluate(paths,self.grades,self.bounds)
        self.assertEqual(result["pairs"],8)
        self.assertEqual(result["points"],1087)
        self.assertEqual(result["by_desk"]["pilot"]["points"],1029)
        source["rows"].reverse()
        with self.assertRaises(ValueError):
            pilot.replay(source,self.spec)

    def test_stress_transport_tampering_and_relabelling(self):
        for salt in ("0"*64,"f"*64):
            def answer(packet):
                return canonical(decide(packet))
            source, actions = stress.exchange(answer, salt)
            self.assertEqual(len(source["rows"]),32)
            self.assertEqual(stress.verify(source),actions)
            self.assertEqual(stress.summarize(actions,self.grades)["letter_pairs"],0)
            source["rows"][0]["request"] = "alien"
            with self.assertRaises(ValueError):
                stress.verify(source)
        with self.assertRaises(ValueError):
            stress.interact(BytesIO(b"{}"),BytesIO())
        with self.assertRaises(ValueError):
            stress.interact(BytesIO(b"x"*65537 + b"\n"),BytesIO())
        with self.assertRaises(ValueError):
            stress.verify(dict(salt="not a salt"))

    def test_stress_queue_mapping_recovers_original_item(self):
        for salt in ("0"*64,"9"*64):
            def by_name(packet):
                view = parse(packet["messages"][1]["content"])
                chosen = min((v["item"],k) for k,v in view["queues"].items()
                             if "book "+k in view["legal"])
                return canonical(dict(action="book " + chosen[1]))
            data,_ = stress.exchange(by_name,salt)
            expected = {k:parse(by_name(p))["action"] for k,p in twins.roots().items()}
            self.assertEqual(stress.verify(data),expected)

    def test_integrity_index_and_rebuild(self):
        data = archive.check()
        self.assertEqual(data["summary"]["hold"]["weight"],1592)
        self.assertEqual(data["contrast"]["shortcut"]["letter_pairs"],0)
        self.assertEqual(data["contrast"]["pilot"]["complete"],8)
        self.assertEqual(data["summary"]["large"]["points"],866)
        self.assertEqual(data["summary"]["large"]["reads"],0)
        self.assertEqual(data["summary"]["large"]["own"],416)
        self.assertEqual(data["summary"]["large"]["strict"],124)
        self.assertEqual(data["summary"]["granite"]["strict"],134)
        for name in archive.EXPECTED:
            self.assertEqual(data["contrast"][name]["correct"],6)
            self.assertEqual(data["contrast"][name]["letter_pairs"],0)
            self.assertEqual(data["usage"][name]["contrast"]["calls"],32)
            source = read(study.ROOT/("contrast-"+name+".json"))
            source["rows"].reverse()
            with self.assertRaises(ValueError):
                contrast_calls.replay(source, name)
        with patch.object(archive,"integrity",return_value={}):
            with self.assertRaisesRegex(ValueError,"archive"):
                archive.check()
