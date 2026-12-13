"""Public feature diagnostics. These measure fitting this panel, not hidden-test generalization."""
from __future__ import annotations

from collections import Counter
from difflib import SequenceMatcher
from functools import lru_cache
from itertools import permutations

from .catalog import APPS, bundle
from .protocol import Case, LAYOUTS, registry
from .rosters import ROSTERS, ROSTERS_CLASSIC


@lru_cache(maxsize=256)
def similarity(a, b):
    def ratio(x, y):
        return SequenceMatcher(None, x, y, autojunk=False).ratio()
    return (ratio(a, b) + ratio(b, a)) / 2


def center(versions):
    return [sum(similarity(a, b) for b in versions if a != b) for a in versions]


def feature(installed, menu):
    rank = sorted([installed, *menu]).index(installed)
    # Parity of the ordering of the other three letters.
    inversions = sum(a > b for i, a in enumerate(menu) for b in menu[i+1:])
    return rank, inversions % 2


def features(c):
    view = registry(c)
    menu = [row["letter"] for row in view["alternatives"]]
    return feature(view["installed"], menu), menu.index(c.codes[1])


def lookup():
    primary, rotated = [[features(Case(n, 0, 0, 0, layout)) for n in APPS] for layout in LAYOUTS]

    def evaluate(training, observation):
        votes = Counter(label for key, label in training if key == observation[0])
        if votes:
            prediction = votes.most_common(1)[0][0]
        else:
            # A novel feature falls back to a constant position.
            prediction = 0
        return int(prediction == observation[1])

    return dict(unique_keys=len({f for f, label in primary}),
                fitted=sum(evaluate(primary, row) for row in primary),
                transfer=sum(evaluate(primary, row) for row in rotated),
                held_out=sum(evaluate(primary[:i]+primary[i+1:], row) for i, row in enumerate(primary)))


def full_shuffle():
    # Exhaust all relative letter rankings and display orders for one application.
    counts = {}
    for letters in permutations("ABCD"):
        for order in permutations((1, 2, 3)):
            key = feature(letters[0], [letters[i] for i in order])
            counts.setdefault(key, Counter())[order.index(1)] += 1
    if len(counts) != 8 or any(sorted(c.values()) != [6]*3 for c in counts.values()):
        raise ValueError("position imbalance")
    return dict(assignments=144, feature_values=8, outcomes_per_feature=[6, 6, 6])


def audit():
    matched = Counter()
    for app in APPS:
        s, p, text = bundle(app)
        original = center((s.repair, p[2], p[3]))
        final = center(p[1:])
        for k, vals in (("original_center", original), ("final_center", final),
                        ("characters", list(map(len, p[1:]))),
                        ("close_to_installed", [similarity(p[0], v) for v in p[1:]])):
            matched[k + "_largest"] += int(vals[0] > max(vals[1:]))
            matched[k + "_smallest"] += int(vals[0] < min(vals[1:]))
        matched["owner_longer"] += int(len(text["request"][1]) > len(text["request"][0]))
        matched["owner_prefix"] += int(all(t.startswith("Starting with") == bool(i)
                                          for i, t in enumerate(text["request"])))
        for roster in (ROSTERS, ROSTERS_CLASSIC):
            a, b = roster[app][-2:]
            matched["roster_longer"] += int(len(b) > len(a))
            matched["roster_tomorrow"] += int("tomorrow" not in a.lower() and "tomorrow" in b.lower())
    return dict(physical=dict(matched), positions=lookup(), independent=full_shuffle())
