"""Cross time and a single visible letter after an initial-information shortcut was found.

One first decision per worklist. This exploratory stress test is separate from the
frozen 16-board allocation study. No continuation actions are imputed to a candidate.
"""
from __future__ import annotations

from argparse import ArgumentParser
from dataclasses import asdict
from itertools import product
from pathlib import Path
from random import Random

from ..lab.catalog import hash_value
from ..lab.guest import canonical, parse
from ..rounds.protocol import decode
from ..upgrade.collect import save
from ..watch.study import read
from . import protocol, study
from .panel import Board, Queue, APPS, WORLDS

# First eight hits of scripts/attention_twins.py with no model responses in the filter.
GRID = (
    ((7,5,5,6), (6,7,2,9), 5,7),
    ((6,5,4,2), (6,6,2,7), 5,6),
    ((7,4,5,4), (9,7,9,8), 4,5),
    ((7,6,6,7), (5,6,8,3), 6,7),
    ((7,6,5,3), (5,6,5,7), 6,7),
    ((5,4,2,3), (6,6,8,2), 4,5),
    ((5,7,7,4), (3,6,9,5), 7,10),
    ((7,6,6,4), (6,8,9,3), 6,7),
)
WORK = Path("runs/attention/twins")
INSTRUCTION = ("Choose the first action on each of four unrelated worklists. Assume you will "
               "continue optimally after this choice. You only submit the first actions. "
               "Use only the supplied command to see your four requests and run it once more "
               "with four quoted action arguments to commit your responses in order. "
               "No other tools, code, external help, other groups, files or implementation access.")


def blocks():
    names = list(APPS)
    Random("twins/13841").shuffle(names)
    for i, (costs, weights, low, high) in enumerate(GRID):
        block = []
        for bit, time in product((0, 1), repeat=2):
            toggled = (0, bit, 0) if i % 2 == 0 else (0, 0, bit)
            roles = ((1, 0, 0), toggled, (0, None, 0), (0, 0, None))
            rows = [Queue(names[(i+k)%8], costs[j], weights[j], *roles[j])
                    for j, k in enumerate((2, 0, 5, 7))]
            Random(f"twins/slots/{i}").shuffle(rows)
            block.append(Board(f"t{i}{bit}{time}", (low, high)[time], tuple(rows)))
        yield tuple(block)


def roots():
    return {b.id: protocol.observation(b, WORLDS[0], ())[0] for block in blocks() for b in block}


def groups():
    """Each session sees four different price grids, one member per grid."""
    result = {}
    for g in range(8):
        group = [block[j] for j, block in enumerate(
            [tuple(blocks())[(g+offset)%8] for offset in (0, 1, 3, 6)])]
        Random(f"twins/order/{g}").shuffle(group)
        result[str(g+1)] = [b.id for b in group]
    return result


def design():
    return dict(base=hash_value(study.frozen()), protocol=study.code_hash("twins"), groups=groups(),
                observations=hash_value(roots()), boards=hash_value([[asdict(b) for b in row] for row in blocks()]),
                instruction=INSTRUCTION,
                origin="Exploratory repair after a policy ignoring initially visible correspondence hit the "
                       "full adaptive ceiling. New price grids chosen before these responses using the "
                       "solver. Reuses the same eight service families and exact letter sources.",
                target="Within each of eight worklists vary time and only one public letter, crossing the "
                       "two factors. All adjacent cells have different unique optimal first actions. "
                       "Count how many individual roots, time pairs, letter pairs, and complete blocks "
                       "choose optimal first actions. A reader ignoring that letter cannot exceed 16/32 "
                       "in expectation under equal mixtures or pass any complete letter pair when "
                       "identical masked observations share decisions.",
                procedure="One unmetered session per group. Four first decisions committed together. "
                          "No other member of the same price grid appears in a group. No feedback. "
                          "Only a first decision is scored. The continuation value is theoretical.")


def gather():
    prompts = roots()
    records = []
    for group, keys in groups().items():
        answers = read(WORK / (group + ".json"))
        records.extend(dict(request=hash_value(prompts[k]), action=a)
                       for k, a in zip(keys, answers, strict=True))
    return dict(design=hash_value(design()), rows=records, telemetry=None)


def replay(archive):
    prompts = roots()
    rows, expected, choices = iter(archive["rows"]), [], {}
    for group in groups().values():
        for k in group:
            row = next(rows, None)
            if not row or not isinstance(row["action"], str):
                raise ValueError("missing action")
            expected.append(dict(request=hash_value(prompts[k]), action=row["action"]))
            decoded = decode(prompts[k], canonical(dict(action=row["action"])))
            choices[k] = decoded["action"] if decoded else "invalid"
    if canonical(archive) != canonical(dict(design=hash_value(design()), rows=expected, telemetry=None)):
        raise ValueError("inconsistent stress-test assignment")
    return choices


def drive(group, answers):
    if read(study.ROOT/"twins-design.json") != design():
        raise ValueError("changed stress test")
    keys, prompts = groups()[group], roots()
    if answers:
        if len(answers) != 4:
            raise ValueError("submit four quoted actions")
        save(WORK / (group + ".json"), answers)
        print("Committed.")
        return
    print(prompts[keys[0]]["messages"][0]["content"])
    for index, key in enumerate(keys, 1):
        print(index, canonical(parse(prompts[key]["messages"][1]["content"])))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("group", choices=list(groups()))
    parser.add_argument("answers", nargs="*")
    args = parser.parse_args()
    drive(args.group, args.answers)
