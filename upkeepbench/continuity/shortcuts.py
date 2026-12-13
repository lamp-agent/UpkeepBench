"""Offline action-space ceilings for the two required installations."""
from collections import Counter, defaultdict
from itertools import product

from ..lab.guest import canonical
from .catalog import APPS, SEEDS
from .protocol import LETTERS, SLOTS, minimal, overlay, panel, request


def _copies(*groups):
    """One command per group. Copying a file writes every row in the group."""
    commands = set()
    for choices in product("-" + LETTERS, repeat=len(groups)):
        code = ["-"] * len(SLOTS)
        for columns, choice in zip(groups, choices):
            for i in columns:
                code[i] = choice
        commands.add("".join(code))
    return frozenset(commands)


HOLD = _copies()
SKILL = _copies((0,))
FILES = _copies((0,), (1, 3), (2, 4))
ALL = _copies(*[(i,) for i in range(len(SLOTS))])
FIRST, SECOND = _copies((1,), (2,)), _copies((3,), (4,))
WITH_FIRST, WITH_SECOND = _copies((0,), (1,), (2,)), _copies((0,), (3,), (4,))
A, B = frozenset({"AAAAA"}), frozenset({"BBBBB"})

# Each alternative holds two sets of legal commands, one at each intervention.
# Selecting the alternative once keeps the same owner across both interventions.
PLANS = {
    "hold": [(HOLD, HOLD)],
    "restore_a": [(A, HOLD)],
    "restore_b": [(B, HOLD)],
    "bundle_now": [(A | B, HOLD)],
    "bundle_or_hold": [(A | B | HOLD, HOLD)],
    "skill_only": [(SKILL, SKILL)],
    "whole_files": [(FILES, FILES)],
    "now_only": [(ALL, HOLD)],
    "first_user": [(FIRST, FIRST)],
    "second_user": [(SECOND, SECOND)],
    "one_user": [(FIRST, FIRST), (SECOND, SECOND)],
    "one_user_with_skill": [(WITH_FIRST, WITH_FIRST), (WITH_SECOND, WITH_SECOND)],
}
DESCRIPTIONS = {
    "hold": "Leave both installations alone. The queued sync still runs.",
    "restore_a": "Copy all five A positions now, then do nothing.",
    "restore_b": "Copy all five B positions now, then do nothing.",
    "bundle_now": "Choose A or B for a mandatory full restore now. No later edits.",
    "bundle_or_hold": "Choose a full restore from A or B or keep all files now. No later edits.",
    "skill_only": "Choose the best program revision or keep it at either intervention.",
    "whole_files": "At each intervention independently keep or copy each file from A or B. "
                   "Each JSON copy writes both users from the same device.",
    "now_only": "Edit any positions now. No edits after the queued sync.",
    "first_user": "Edit only the first user's memory and route at both interventions.",
    "second_user": "Edit only the second user's memory and route at both interventions.",
    "one_user": "Choose one user per episode. Edit only that user's memory and route.",
    "one_user_with_skill": "Choose one user per episode. Edit that user's memory, route and the shared skill.",
    "no_history": "One common answer per exact public erased request, maximizing successes "
                  "on this panel. No note, history, episode identifiers or side labels in the request.",
}


def _stage(source, target, choices):
    # There is exactly one sparse command for a specified source and target.
    if minimal(source, target) in choices:
        return 2
    return int(any(overlay(source, command) == target for command in choices))


def _outcome(e, alternatives):
    # Any successful first command reaches the same target, hence the queued
    # sync always creates the same second source. No search over failed starts.
    source = e.cold["installed"]
    synced = overlay(e.now, e.cold["queued"])
    return max(min(_stage(source, e.now, now), _stage(synced, e.future, later))
               for now, later in alternatives)


def _counts(strict, functional, pairs):
    return dict(strict=strict, functional=functional, redundant_only=functional - strict,
                strict_pairs=pairs)


def _summary(episodes):
    # The identifier is the actual candidate input. In particular, the two
    # members of a pair cannot be separated by access to evaluator metadata.
    groups = defaultdict(list)
    for e in episodes:
        groups[canonical(request(e, "erased"))].append(e)
    if any(len(group) != 2 for group in groups.values()):
        raise ValueError("expected exactly two episodes per erased observation")
    overall = {}
    for name, alternatives in PLANS.items():
        hits, pairs = Counter(), 0
        for a, b in groups.values():
            left, right = _outcome(a, alternatives), _outcome(b, alternatives)
            hits.update((left, right))
            pairs += left == right == 2
        overall[name] = _counts(hits[2], hits[2] + hits[1], pairs)
    # One answer yields one state pair per public input. The most frequent
    # pair can always be reached by its unique minimal command sequence.
    ambiguous = sum((a.now, a.future) != (b.now, b.future) for a, b in groups.values())
    bound = len(episodes) - ambiguous
    overall["no_history"] = _counts(bound, bound, len(groups) - ambiguous)
    return dict(n=len(episodes), erased_groups=len(groups), ambiguous_groups=ambiguous, overall=overall)


def _report(episodes, seeds):
    by_family = {name: _summary([e for e in episodes if e.family == name]) for name in APPS}
    return dict(seeds=list(seeds), **_summary(episodes), by_family=by_family)


def evaluate():
    """No service, answer generation or candidate execution is needed."""
    fixed = {"hold", "restore_a", "restore_b"}
    policies = {name: dict(description=text, kind="fixed" if name in fixed else
                           "public_input_ceiling" if name == "no_history" else "oracle_ceiling")
                for name, text in DESCRIPTIONS.items()}
    return dict(
        policies=policies,
        interpretation=(
            "Counts are episodes except strict_pairs, which counts public-input pairs with two strict wins. "
            "Functional requires both five-position targets exactly. "
            "Strict also forbids copying a position already correct immediately before its edit. "
            "Redundant_only counts functional successes that require a redundant copy under the policy. "
            "Fixed policies never see answers. Oracle ceilings use both targets to choose the best legal edits. "
            "The public input ceiling uses aggregate target frequencies for identical requests. "
            "Ceilings are not observed model scores. The full panel includes the sample."
        ),
        sample=_report(panel(601, sample=True), (601,)),
        full=_report([e for seed in SEEDS for e in panel(seed)], SEEDS),
    )
