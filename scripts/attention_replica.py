"""Score a prospective local replica without replacing any archived runs."""
import argparse
from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from upkeepbench.attention import contrast_calls, desks, score, stress, study
from upkeepbench.lab.catalog import hash_value
from upkeepbench.upgrade.collect import save
from upkeepbench.watch.study import read


def evaluate(raw):
    spec = study.frozen()
    label = raw["label"]
    if label not in spec["models"]:
        raise ValueError("unknown model")
    if raw.get("design") == hash_value(contrast_calls.design()):
        actions = contrast_calls.replay(raw, label)
        summary = stress.summarize(actions, desks.load())
        return dict(label=label, source=hash_value(raw), design=raw["design"], contrast=summary)
    paths = study.replay(raw, label, spec)
    grades = desks.load()
    limits, _ = score.limits(grades)
    results = {}
    for mode, policy in paths.items():
        data = score.evaluate(policy, grades, limits)
        cost = Counter()
        for row in raw["rows"]:
            if row["tag"].startswith(mode + "-"):
                cost.update(row["record"]["usage"])
                cost["calls"] += 1
        results[mode] = dict(**data, usage=dict(cost), same_label_prior_desk=data["by_desk"][label]["points"])
    return dict(label=label, source=hash_value(raw), design=hash_value(spec), arms=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("transcript", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    report = evaluate(read(args.transcript))
    save(args.out, report)
    if "contrast" in report:
        print("letters", report["contrast"]["correct"], "/ 32 first decisions")
        return
    for name, arm in report["arms"].items():
        print(name, arm["points"], "/", arm["weight"], "priority points")


if __name__ == "__main__":
    main()
