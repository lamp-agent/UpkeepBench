"""Behavioral contracts shared by all development scenario builders."""
from __future__ import annotations

import json
import unittest
from copy import deepcopy
from functools import wraps

from upkeepbench.core import LAYERS, PHASES, VARIANTS, Case
from upkeepbench.suite import (
    BUILDERS, MAX_EDITS, apply, candidates, canonical, catalogue, control, observation,
)


SEEDS = (0, 7, 2026)


def failed_phases(case: Case, patch: dict[str, str]) -> set[str]:
    state = apply(case, patch)
    return {p.phase for p in case.probes if p.run(deepcopy(state)) != p.expected}


def each_case(check):
    @wraps(check)
    def run(self):
        for seed in SEEDS:
            for case in catalogue(seed).values():
                with self.subTest(seed=seed, family=case.family, variant=case.variant):
                    check(self, case)
    return run


class ScenarioContracts(unittest.TestCase):
    def test_matched_worlds(self):
        for seed in SEEDS:
            families = set()
            for build in BUILDERS:
                with self.subTest(seed=seed, builder=build.__module__):
                    group = build(seed)
                    self.assertEqual(tuple(c.variant for c in group), VARIANTS)
                    first = group[0]
                    self.assertNotIn(first.family, families)
                    families.add(first.family)
                    for case in group:
                        self.assertEqual(case.family, first.family)
                        self.assertEqual(case.brief, first.brief)
                        self.assertEqual(case.choices, first.choices)
                        if case.variant == "healthy":
                            self.assertNotEqual(case.symptom, first.symptom)
                        else:
                            self.assertEqual(case.symptom, first.symptom)
            self.assertTrue({"archive", "digest", "ledger"} <= families)

    def test_observations_are_distinct_reproducible_and_public_only(self):
        for seed in SEEDS:
            cases = catalogue(seed)
            public = {key: observation(case) for key, case in cases.items()}
            self.assertEqual(len(public), len(BUILDERS) * len(VARIANTS))
            self.assertEqual(len({canonical(x) for x in public.values()}), len(public))
            self.assertEqual(json.loads(canonical(public)), public)
            self.assertEqual(public, {k: observation(c) for k, c in catalogue(seed).items()})
            for key, obs in public.items():
                self.assertEqual(set(obs), {
                    "version", "instruction", "task", "last_event", "records", "settings", "allowed",
                })
                self.assertTrue(obs["records"])
                for text in [obs["task"], obs["last_event"], *obs["records"]]:
                    self.assertIsInstance(text, str)
                    self.assertTrue(text.strip())
                self.assertEqual(obs["settings"], cases[key].state)
                self.assertEqual(obs["allowed"], cases[key].choices)

    @each_case
    def test_state_and_allowed_edits(self, case):
        self.assertEqual(set(case.state), set(LAYERS))
        for layer, fields in case.state.items():
            self.assertIsInstance(fields, dict)
            for key, value in fields.items():
                self.assertIsInstance(key, str)
                self.assertTrue(key)
                self.assertNotIn(".", key)
                self.assertIsInstance(value, str)
        for path, values in case.choices.items():
            layer, key = path.split(".")
            self.assertIsInstance(values, list)
            self.assertTrue(all(isinstance(v, str) for v in values))
            self.assertGreaterEqual(len(set(values)), 2)
            self.assertEqual(len(values), len(set(values)))
            self.assertIn(case.state[layer][key], values)
            if path in case.reference:
                self.assertNotEqual(case.reference[path], case.state[layer][key])

    @each_case
    def test_noop_and_reference_behavior(self, case):
        self.assertEqual({p.phase for p in case.probes}, set(PHASES))
        self.assertGreaterEqual(sum(p.phase == "future" for p in case.probes), 2)
        self.assertEqual(len({p.name for p in case.probes}), len(case.probes))
        original = deepcopy(case.state)
        self.assertEqual(control(case, "noop"), {})
        failures = failed_phases(case, {})
        self.assertNotIn("protected", failures)
        if case.variant in ("transient", "healthy"):
            self.assertEqual(case.reference, {})
            self.assertFalse(failures)
        else:
            self.assertIn("future", failures)
        self.assertLessEqual(len(case.reference), MAX_EDITS)
        self.assertEqual(control(case, "reference"), case.reference)
        self.assertFalse(failed_phases(case, case.reference))
        self.assertNotIn("replay", failed_phases(case, control(case, "replay")))
        self.assertEqual(case.state, original)

    @each_case
    def test_reference_requires_its_fault_layers(self, case):
        layers = {path.split(".")[0] for path in case.reference}
        if case.variant in LAYERS:
            self.assertEqual(layers, {case.variant})
        elif case.variant == "coupled":
            self.assertGreaterEqual(len(layers), 2)
            # Ablate one layer at a time, without assuming the patch is unique.
            for layer in layers:
                partial = {k: v for k, v in case.reference.items()
                           if not k.startswith(layer + ".")}
                self.assertTrue(failed_phases(case, partial), layer)

    def test_legal_patches_run_and_protected_checks_detect_regressions(self):
        needs_future = set()
        for case in catalogue(SEEDS[0]).values():
            with self.subTest(family=case.family, variant=case.variant):
                sizes = []
                detected = False
                for patch in candidates(case):
                    sizes.append(len(patch))
                    failures = failed_phases(case, patch)
                    if "protected" in failures:
                        detected = True
                    if case.reference and failures == {"future"}:
                        needs_future.add(case.family)
                self.assertEqual(sizes[0], 0)
                self.assertEqual(sizes, sorted(sizes))
                self.assertTrue(detected, "No allowed edit could break the protected behavior")
        self.assertEqual(needs_future, {c.family for c in catalogue(SEEDS[0]).values()},
                         "Every family must include a plausible correction caught only by future tasks")

    @each_case
    def test_invalid_edits_are_rejected(self, case):
        first = next(iter(case.choices))
        unknown = max(case.choices[first], key=len) + "!"
        for bad in ([], {"unknown.field": "x"}, {first: None}, {first: False}, {first: unknown}):
            with self.assertRaises(ValueError):
                apply(case, bad)
        if len(case.choices) > MAX_EDITS:
            too_many = {k: case.choices[k][0] for k in list(case.choices)[:MAX_EDITS + 1]}
            with self.assertRaises(ValueError):
                apply(case, too_many)
